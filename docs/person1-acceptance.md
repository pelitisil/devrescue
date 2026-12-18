# Kişi 1 — Veri ve kimlik kabul kanıtları

**Beyza Ayan · V5-A · 18 Aralık 2026 · Ortak şema 3**

Bu kayıt [Kişi 1 PRD 1.3](prd/01_Kisi_1_Veri_Kimlik.md) ile
[Ortak PRD 1.3 §14–15](prd/00_Ortak_PRD_1_3.md) için mevcut kanıtı ve
kalan işleri ayırır. [Yöntem belgesi](person1-data-methodology.md) ölçüm
birimlerini, kaynak karşılaştırmasını ve yorumlama sınırlarını açıklar.
**Nihai fiziksel teslimat, temiz kurulum ve ekip kabulü açıktır.**

## 1. İncelenen sürümler ve kanıt sahipleri

| İnceleme | Dayanak | Kapsam ve sonuç |
| --- | --- | --- |
| Kişi 2 — Zeynep'in akran incelemesi | [15 Aralık teknik kaydı](technical-real-acceptance.md), PR #25 başı `cd95371` | Önceki birleşik sağlayıcı, teknik tüketici ve grafik arayüzü. O koşuda tam ZIP ve Zenodo metadata doğrulaması yapılmadı. V4, V5 belgeleri ve nihai paket bu incelemenin dışında. |
| Codex bağımsız V4 incelemesi | `cd95371` tabanındaki commit edilmemiş V4 çalışması ve yerel paketler | İlk incelemede iki Medium ve bir Low düzeltme istendi. Yeniden kabul sonucu `APPROVED WITH MINOR FOLLOW-UPS`. Paket bütünlüğü `APPROVED`. Ardından V4-04 düzeltildi ve test edildi. |
| V4 kod kaydı | `05550d2b776cfea2937bb23bd92668710d039c96` | Dört düzeltmeyi içerir. Mevcut fiziksel paket bu commit'ten önce üretildi. |
| Codex birleşik entegrasyon incelemesi | `b830e4ca7d4d670b5c5238771b1c2487902febe0`, birleşen develop `f3df0f4` | Gerçek veri sağlayıcısı ve geçmiş ML entegrasyonu için `APPROVED WITH MINOR FOLLOW-UPS`. V4 bütünlüğü `APPROVED`. Kapsam geçmiş olaylar ve özelliklerdir. |

Codex kontrolleri teknik kanıt sağlar. Ekip üyesinin akran onayı ayrıca
kaydedilmelidir. Güncel veri çıktılarının bağımsız inceleyeni Zeynep'tir.
Ömer'in UI ve çalıştırma paketini inceleme görevi Beyza'da açık kalır.

## 2. V1–V5 gereksinim izlenebilirliği

| Kişi 1 PRD gereksinimi | Uygulama veya belge | Test veya fiziksel kanıt | Güncel durum | Kalan sınır |
| --- | --- | --- | --- | --- |
| V1 · §2–4, ham alanlar ve köken | [raw_io.py](../src/devrescue/data/raw_io.py), [alan sözlüğü](raw-field-dictionary.md) | [Kaynak manifesti](source_manifest.json), [koleksiyon ayrımı](../tests/data/test_raw_io.py#L63), [commit zamanı](../tests/data/test_raw_io.py#L177) | Yerel arşiv ve iki ZIP üyesi doğrulandı. 3.015 commit, 1.469 PR, 5.645 PR yorumu. | HTTP 429 nedeniyle yayıncı denetiminde kayıtlı metadata esas alındı. |
| V2 · §3, zamanlı kanıt ve çakışma | [identity.py](../src/devrescue/data/identity.py), [account_identity.py](../src/devrescue/data/account_identity.py), [canonical_identity.py](../src/devrescue/data/canonical_identity.py), [sha_reference.py](../src/devrescue/data/sha_reference.py) | [PR üyeliği](../tests/data/test_identity.py#L112), [kanonik seçim](../tests/data/test_canonical_identity.py#L75), [çakışma](../tests/data/test_canonical_identity.py#L138), [referans özeti](../tests/data/test_sha_reference.py#L245) | 184 hesap, 2.718 retrospektif eşleşme, 297 eşleşmeyen SHA, 0 çakışma. | Katı politikada zamansal commit–hesap kanıtı yok. [9 Aralık eki](decisions.md) ayrı politika tanımlar. |
| V3 · §2–4, tek kesim sağlayıcısı | [asof.py](../src/devrescue/data/asof.py), [event_provider.py](../src/devrescue/data/event_provider.py), [technical_input.py](../src/devrescue/data/technical_input.py) | [kesim ve etkinlik](../tests/data/test_event_provider.py#L169), [ayrı hedefler](../tests/data/test_event_provider.py#L291), [çalıştırma örneği](event-provider.md) | Beş kesim, H/R12/F6, geçmiş çiftler ve teknik bağlantı doğrulandı. | Gözlem kapsamı doğrulanmadı. Kaynaktaki yol gösterimi için yöntem §2'ye bakın. |
| V4 · §2–4 ve §6, sosyal temizlik ve birleşik kalite | [social.py](../src/devrescue/data/social.py), [quality.py](../src/devrescue/data/quality.py), [event_audit.py](../src/devrescue/data/event_audit.py), [event_exports.py](../src/devrescue/data/event_exports.py) | [satır mutabakatı](../tests/data/test_event_exports.py#L147), [teknik üretici](../tests/data/test_event_exports.py#L192), [paket yapısı](event-exports.md) | 5.645 karar, 2.409 temiz yorum, 173 geliştirici, 10.022 tarihsel kanıt. | Paketler önceki üretim sürümüne ait. Sekiz gerçek symlink senaryosu bekliyor. |
| V5 · §4–6, yöntem, doğrulama ve akran incelemesi | [Yöntem ve sınırlılıklar](person1-data-methodology.md), bu kayıt | Birleşik test ve gerçek veri kanıtları §4–5, [teknik akran kaydı](technical-real-acceptance.md) | V5-A yazılı kanıtları hazırlandı. | V5-B, güncel çıktı incelemesi ve Kişi 5 paketinin akran incelemesi açık. |

**Sıfır, eksik ve bozuk veri.** [Boş kaynak testi](../tests/data/test_event_exports.py#L292)
ile [bozuk satır testi](../tests/data/test_raw_io.py#L139) geçerli sıfırı,
karantinayı ve kaynak hatasını ayırır. [Eksik PR sahibi](../tests/data/test_raw_io.py#L189)
ve [bozuk dosya listesi](../tests/data/test_raw_io.py#L225) ayrı denetlenir.
Kişi 1 PRD §4, teknik ağı desteklemeyen bir kaynak için `unsupported` ister.
Tek bir bozuk listenin karantinaya alınması, tüm teknik girdisi eksik bir
arşivin uçtan uca `unsupported` olarak sunulduğunu kanıtlamaz. Bu durum
gerçek RxJava koşusundan çıkarılamaz. Ana dosya hataları sağlayıcıda
`RawInputError` ile bildirilir.

## 3. Ortak kabul ölçütlerine katkı

Aşağıdaki durumlar yalnız belirtilen kanıtın kapsamına aittir. Bağlantılar
birleşik sürümdeki ilgili test tanımlarına gider. Testlerdeki örnek veriler
ile yerel gerçek veri kontrolleri ayrı değerlendirilir.

| Ortak PRD §15 | Uygulama | Test veya fiziksel kanıt | Kişi 1 katkısının durumu | Kalan sınırlılık ve sahiplik |
| --- | --- | --- | --- | --- |
| KAB01 · Veri ve tek kalite raporu | [Ham okuma](../src/devrescue/data/raw_io.py), [temizlik](../src/devrescue/data/social.py), [teknik olaylar](../src/devrescue/data/technical.py) | [birincil neden](../tests/data/test_social.py#L166), [tekrar](../tests/data/test_social.py#L96), [çok dosyalı commit](../tests/data/test_technical_events.py#L57), `quality_report.json` | Kişi 1'in sosyal ve kimlik sayımları ile Kişi 2'nin teknik sonuçları birleşti. | Ortak ölçüt. Güncel V4/V5 çıktısı için karşılıklı inceleme açık. |
| KAB02 · Grafik girdileri | [builders.py](../src/devrescue/graphs/builders.py) | [iki yönde 2 + 3 = 5](../tests/graphs/test_builders.py#L69), [ortak modül ayrımı](../tests/graphs/test_builders.py#L79) | Temiz yorum uçları ve teknik katkılar ayrı taşındı. | Grafik Kişi 2'ye, metrikler ve görseller Kişi 4'e ait. |
| KAB03 · Geçmiş kimlik, olay, aday ve özellik | [Sağlayıcı](../src/devrescue/data/event_provider.py), [adaylar](../src/devrescue/ml/candidates.py), [özellikler](../src/devrescue/ml/features.py) | [gelecek kimlik](../tests/data/test_identity.py#L181), [gelecek yol](../tests/data/test_technical_events.py#L81), [aday ve özellik](../tests/integration/test_graph_ml_scoring.py#L246) | Kişi 1'in kimlik ve zaman sınırı doğrulandı. Gerçek beş kesim §4'te. | Kişi 3 sahibi, Kişi 4 inceleyen. Tam hedef kapsamı ve gerçek RF deneyi açık. |
| KAB04 · Ayrılma riski girdileri | [context.py](../src/devrescue/context.py), [removal.py](../src/devrescue/risk/removal.py) | [kapsam uyarıları](../tests/graphs/test_builders.py#L125), teknik raporda `module_missing_identity` | R12 ve eksik kimlik bilgisi sağlandı. | Risk hesabı ve sıralamasını Kişi 4, incelemeyi Kişi 5 üstlenir. Burada risk sonucu kabulü verilmez. |
| KAB05 · Öneride eski bağ | [engine.py](../src/devrescue/recommendations/engine.py) | [sessiz kalan eski bağ](../tests/recommendations/test_engine.py#L187), [RF çağrısı sınırı](../tests/recommendations/test_engine.py#L142) | H geçmişi ve F6 ayrımı sağlandı. | Gerçek modelle öneri doğrulaması açık. Uygulayan Kişi 5, inceleyen Kişi 4. |
| KAB06 · UI ve çalışma paketi | [UI](../src/devrescue/ui/home.py), [durum](../src/devrescue/ui/state.py) | [seçim değişimi](../tests/ui/test_ui_kab06.py#L26), [indirme ve gizlilik](../tests/ui/test_ui_kab06.py#L59) | Sentetik test kanıtı mevcut. | Ömer'in paketini Beyza'nın bağımsız incelemesi açık. |
| KAB07 · Gerçek uçtan uca akış | [orchestration.py](../src/devrescue/orchestration.py), [scoring.py](../src/devrescue/ml/scoring.py) | [bağlam](../tests/integration/test_context_orchestration.py#L129), [model eksikliği](../tests/integration/test_context_orchestration.py#L186) | Gerçek sağlayıcıdan grafik ve geçmiş özelliklere kadar doğrulandı. | Risk, gerçek skorlama, öneri ve UI zincirinin tamamı açık. |
| KAB08 · Yeniden üretim ve teslim | [Dışa aktarım](../src/devrescue/data/event_exports.py), [eğitim](../src/devrescue/ml/training.py) | [tekrarlı üretim](../tests/data/test_event_exports.py#L237), [bağımsız hash](../tests/data/test_event_exports.py#L309), §5'teki paketler | Önceki olay paketleri doğrulandı. | V5-B temiz kurulum, tam ürünün yeniden üretimi, eğitimli RF ve Precision/Recall/F1 açık. |

## 4. Test ve gerçek veri kanıtları

### Birleşik kodun Windows testleri

Önceki birleşik entegrasyon koşusu **`b830e4c` üzerinde 900 passed, 8 skipped**
ile sonuçlandı. Bu sayılar V5-A belge düzenlemesinde yeniden çalıştırılan bir
tam test koşusuna ait değildir. Hedefli gruplar örtüşür ve genel toplama eklenmez.

| Koşu | Geçen | Atlanan | Başarısız |
| --- | ---: | ---: | ---: |
| Tam pytest | 900 | 8 | 0 |
| `test_event_provider.py` ve `test_event_exports.py` | 124 | 8 | 0 |
| Yalnız `test_event_exports.py` | 106 | 8 | 0 |
| ML aday, özellik, skorlama ve eğitim testleri | 184 | 0 | 0 |
| Grafikler ve entegrasyon | 48 | 0 | 0 |
| ML dosyaları, veri kümesi ve etiketler | 51 | 0 | 0 |

Önceki V4 incelemesinde 852 test geçti ve 8 test atlandı. V4-04 için 15
senaryo eklendi. Birleşik kodda geçen test sayısı bunun üzerine 33 arttı.
Ruff lint, feature dalına ait 10 Python dosyasının format kontrolü ve
`git diff --check` başarılıydı. Develop kaynaklı format farkları §7'de ayrıldı.

### Beş kesim ve zaman sınırı

| Kesim (UTC 00:00) | Geçmiş yorum | Hedefte gözlenen | Teknik katkı | U6 | Elenen geçmiş çift | Aday | Özellik değeri |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Train A · 2013-07-01 | 226 | 510 | 445 | 25 | 39 | 261 | 1.566 |
| Train B · 2014-01-01 | 736 | 753 | 1.212 | 49 | 104 | 1.072 | 6.432 |
| Validation · 2014-07-01 | 1.489 | 398 | 2.500 | 70 | 153 | 2.262 | 13.572 |
| Test · 2015-01-01 | 1.887 | 464 | 3.143 | 59 | 129 | 1.582 | 9.492 |
| C · 2015-08-06 | 2.409 | — | 3.464 | 48 | 107 | 1.021 | 6.126 |

[Elenen çiftlerin](../src/devrescue/ml/candidates.py) iki ucu da ilgili U6
kümesindedir. Her satırda aday sayısı `n × (n − 1) / 2 − elenen` formülüyle
kontrol edildi. Dört ML kesiminde 5.177, C dahil **6.198 aday çift** ve
**37.188 özellik değeri** doğrulandı. Aynı çift birden fazla dönemde
sayılabilir. C'deki çizgi hedef dönemi tanımlanmadığını gösterir.

Birleşik kabulde geçmiş ve hedef yorum kimliklerinin ayrılığı, grafik
ağırlıkları, aday kümesi ve altı özellik bağımsız hesapla karşılaştırıldı.
Bellek kopyasından kesim ve sonrasındaki olaylar çıkarıldığında beş kesimin
grafikleri, adayları ve özellikleri aynı kaldı. Sabit kimlik sözlüğü korundu.
Örneğin Train A'da 5.095 ham yorum ve 11.182 dosya olayı, C'de 105 ham yorum ve
0 dosya olayı çıkarıldı. V5-A sayısal kontrolünde aynı sağlayıcı üzerinden
beş kesimin sayımları ve özellik hesapları yeniden doğrulandı.

- **Zaman ve kimlik.** [`test_start_included_end_excluded_for_both_event_types`](../tests/graphs/test_builders.py#L95),
  [`test_strict_policy_keeps_login_social_behavior_and_no_retrospective_commit_map`](../tests/data/test_event_provider.py#L193)
  ve [`test_cutoff_and_future_rename_evidence_do_not_change_past_output`](../tests/data/test_technical_modules.py#L164).
- **Sosyal olaylar.** [`test_comments_between_same_pair_remain_separate`](../tests/data/test_social.py#L65),
  [`test_conflicting_duplicates_go_to_quarantine`](../tests/data/test_social.py#L112) ve
  [`test_late_alias_of_known_account_remains_a_canonical_self_comment`](../tests/data/test_event_provider.py#L281).
- **Kontrollü kabul.** [`test_partial_snapshot_still_rejects_bad_time_graph_and_missing_history`](../tests/ml/test_candidates.py#L144),
  [`test_partial_snapshot_still_rejects_bad_time_and_graph`](../tests/ml/test_features.py#L158) ve
  [`test_missing_or_incompatible_identity_provenance_is_unavailable`](../tests/ml/test_scoring.py#L699).
- **Etiket ve eğitim sınırı.** [`test_incomplete_observation_horizon_has_explicit_error_code`](../tests/ml/test_labels.py#L95),
  [`test_incomplete_tuning_horizon_is_rejected_before_rf_fit`](../tests/ml/test_training.py#L219) ve
  [`test_test_labels_and_features_do_not_change_model_sampling_or_threshold`](../tests/ml/test_training.py#L287).

PR #22 ve #26 ile tam SHA sürümü ve manifest özeti uyumu, geçerli `partial`
grafiklerden aday ve özellik üretimi doğrulandı. Geçersiz durum, zaman,
kenar ve geçmiş çift girdileri reddedildi. Gerçek model bulunmadığında
skorlama `unavailable` döndü. Modelle çalışan testler sentetik girdilere aittir.

`observed_until=null`, `INCOMPLETE_HORIZON` ve
`rxjava_pr_comment_coverage_unverified` korundu. Birleşik incelemedeki eğitim
giriş denemesi yalnız dönem metadatası ve boş satırlarla yapıldı. İlk dönemin
`observed_until` denetiminde durdu. Negatif örnekleme ve RF oluşturma
çağrılarının her biri 0'dı. [Zamansal veri kümesi](../src/devrescue/ml/dataset.py)
için `build_temporal_dataset` hâlen `ModuleNotReady` üretir.
`assemble_temporal_dataset` hazır dönem girdileri bekler. Gerçek veride
tamamlanmış `PreparedSplit`, negatif etiket, RF veya başarı ölçümü yoktur.

## 5. V4 bulguları ve fiziksel paket kanıtı

| Bulgu | Kontrol ve gerçek test | Durum | Kanıtın sınırı |
| --- | --- | --- | --- |
| V4-01 · Paket sınırı | [Windows junction](../tests/data/test_event_exports.py#L371), [symlink](../tests/data/test_event_exports.py#L338) | CLOSED | Dış hedef, bozuk, döngüsel ve kök junction senaryoları geçti. Bağımsız denetimde manifest yerindeki junction da dosya açılmadan reddedildi. |
| V4-02 · Dışlanan hesap adları | [eski ve yeni login](../tests/data/test_event_exports.py#L401), [ID çakışması](../tests/data/test_event_exports.py#L455) | CLOSED | Sentetik eski bot adı, yeni login ve SHA aynı `dev:current` kimliğine bağlandı. Hesap sosyal ve teknik etkinlikten çıkarıldı. |
| V4-03 · Zorunlu yapı | [eksik CSV](../tests/data/test_event_exports.py#L491), [alt manifest](../tests/data/test_event_exports.py#L595), [yol sınırı](../tests/data/test_event_exports.py#L547) | CLOSED | Yeni hash verilse de eksik paket, tutarsız alt manifest ve geçersiz referans reddedildi. |
| V4-04 · Alt belgelerin sürüm türü | [üç belgede tam sayı testi](../tests/data/test_event_exports.py#L575) | CLOSED | İki kalite raporu ve teknik manifestte `true`, `3.0`, `"3"`, `null` ve `4` reddedildi. İlgili özetleri yenileyen 15 senaryo geçti. |

Windows hesabındaki ayrıcalık sınırı nedeniyle gerçek symlink oluşturma
denemeleri 1314 hatası verdi. Atlanan sekiz senaryo dosya, manifest, dizin,
teknik alt dosya, bozuk bağlantı, döngü, bağlantı zinciri ve paket içi
bağlantıdır. Junction sonuçları ayrı kanıttır. Gerçek symlink koşusu
uygun yetkili bir ortamda tekrarlanmalıdır.

**Yerel paketler.** Her dizinde 12 dosya vardır. Aşağıdaki özetler paketin
dışında saklanan `manifest.json` SHA256 değerleridir. Dizinler Git'e dahil
edilmediği için yollar depo köküne göre verilmiştir.

| Dizin çifti | İki üretimde ortak manifest SHA256 |
| --- | --- |
| `artifacts/person1-v4` ve `artifacts/person1-v4-repeat` | `50e8020d33699b6522dc9b5786fcf60d91aadaa04d92322cdb3d7275eabf759a` |
| `artifacts/person1-v4-fixed` ve `artifacts/person1-v4-fixed-repeat` | `d778dab9f6f1f7e555e81969032c48b8941fd50ac9ad5412e534a4988a7337b2` |

Dört dizin kendi özetiyle doğrulandı. Düzeltilmiş iki paketin bağımsız
özetleri ayrıca yerel `artifacts/person1-v4-fixed.sha256` dosyasında saklanır.
Önceki bağımsız incelemede geçici dizindeki üçüncü üretim
de düzeltilmiş paketle 12/12 dosyada birebir eşleşti. İki sürüm arasında
yalnız `identity_map.csv` ve `manifest.json` değişti. Kimlik tablosunda yalnız
1.494 bot ve 5 ghost kaydının `reason_code` alanı değişti. Düzeltilmiş
`identity_map.csv` SHA256 değeri
`4346d5a32f8695c52bfdd0aae43c328ae23cc82c7d43dc486f9e73ae0a7fc665`.

Düzeltilmiş manifestin Git tabanı `cd95371b84abf76fd3d6371ba4fe8476f166fde0`,
çalışma ağacı bilgisi `code.dirty=true` değerindedir.
Birleşik kodla 26 üretici dosyasının 25'i eşleşti. Tek fark
`event_exports.py` içindeki V4-04 kontrolüdür. Birleşik incelemede C'deki
sekiz CSV'nin tüm alanları ve iki kalite raporunun karşılaştırılan verileri
sağlayıcıyla eşleşti. Bu sonuç eski paketi yeni commit ile üretilmiş yapmaz.
[PR #23 giriş paketi ve ZIP](technical-real-acceptance.md) de kendi tüketici
sürümüyle saklanır. [Doğrulama komutu](event-exports.md) çalıştırılırken
incelenen dizine karşılık gelen bağımsız özet kullanılmalıdır.

## 6. G0–G4 geçişleri

[Ortak PRD §14](prd/00_Ortak_PRD_1_3.md) ekip teslimlerini,
[Kişi 1 PRD §5](prd/01_Kisi_1_Veri_Kimlik.md) veri tarafındaki katkıyı
belirler. Bir katmanda kanıt bulunması bütün ekibin geçişini onaylamaz.

| Kapı | Kişi 1 kanıtı | Ekip düzeyinde kalan koşul |
| --- | --- | --- |
| G0 · Ortak şema ve örnek | [Şema 3](../contracts/types.py), [sentetik örnek](../tests/fixtures/person1_raw_social_identity.json), [sözleşme testi](../tests/data/test_person1_g0_contract.py#L37) | Rolün örneği mevcut. Tüm rollerin ortak örnek ve imza onayları bu incelemede doğrulanmadı. |
| G1 · Gerçek kaynak ve kapsam | Alan profili, kimlik kapsamı, [yöntem §9 karşılaştırması](person1-data-methodology.md) | Veri kanıtı mevcut. Hedef gözlem tamlığı ve gerçek sınıf yeterliliği açık. |
| G2 · Gerçek as-of ve yeniden üretim | [Sağlayıcı komutu](event-provider.md), beş kesim, grafikler, adaylar ve özellikler | Kısmi entegrasyon. Gerçek etiketli eğitim/doğrulama tablosu ile risk ve UI bağlantısının tümü doğrulanmadı. |
| G3 · Tüm tüketiciler ve yöntem | Geçmiş ML ve teknik tüketici sınandı. | **Açık.** Kapsam kararı, yöntem dondurma, gerçek RF testi, öneriler ve tüm tüketicilerle uyum bekliyor. |
| G4 · Temiz kurulum ve teslim | Önceki paketlerin doğrulama kanıtı var. | **Açık.** Temiz kurulum, yeniden üretim, akran incelemeleri, bütünleşik kabul, rapor ve sunum provası bekliyor. |

## 7. Takip maddeleri ve sonraki doğrulama

| Kayıt | Kapsam ve kanıt | Sorumlu ve sonraki adım |
| --- | --- | --- |
| INT-01 · Bellekte sürüm türü | `metadata.schema_version=3.0` sayısal eşitlikten dolayı [sağlayıcı](../src/devrescue/data/event_provider.py#L200), [bağlam](../src/devrescue/context.py#L60), [grafik](../src/devrescue/graphs/builders.py#L20), [aday](../src/devrescue/ml/candidates.py#L44) ve [skorlama](../src/devrescue/ml/scoring.py#L42) denetimlerinden geçebildi. Gerçek girişlerde değer tam sayı 3'tür. | Beyza, Ömer, Zeynep ve Nisanur ortak tür denetimini koordine etmeli. V4-04 fiziksel belgeleri kapsar. |
| INT-02 · Eski uygulama bilgisi | [Sağlayıcı](event-provider.md), [sözleşme](contracts.md) ve [karar kaydı](decisions.md) güncel geçmiş ML davranışını ve eğitim engelini ayırır. | Kişi 1 V5-A belge güncellemesi. Yeni yöntem kararı alınmadı. |
| INT-03 · UNC yol denetimi | [`test_network_paths_are_not_loaded`](../tests/ml/test_artifacts.py#L216) Windows'ta geçti. Önceki Linux bulgusundaki yol ayrıştırma farkı birleşik incelemede POSIX simülasyonunda gözlendi. | Nisanur, [model dosyası yolunu](../src/devrescue/ml/artifacts.py#L129) Linux'ta doğrulamalı. Birleşik incelemede yerel Linux testi yapılmadı. |
| INT-04 · Format borcu | Depodaki 35 format farkının 10'u develop üzerinden gelen dosyalarda da mevcut. Bu 10 dosyanın merge öncesinde de farkı vardı. | İlgili ekip dosyalarının sahipleri. V5-A kapsamında format veya kod değişikliği yapılmadı. |

### V5-B ve ayrı akran işleri

1. Belge commit'inden sonra temiz bir kurulumda kod sürümünü, bağımlılıkları,
   kaynak manifestini, sabit SHA referansını ve kuralları doğrula. Kaynak ve
   çıktı dizinlerini birbirinden ayır.
2. [Dışa aktarım komutuyla](event-exports.md) iki yeni dizinde üretim yap.
   Önceki dizinleri koru. Manifest özetini paket dışında kaydet, her dosyanın
   baytlarını, boyutunu, hash'ini ve ilgili CSV satır sayılarını karşılaştır.
3. Beş kesim ve C mutabakatını tekrarla. Kaynak sürümü farklarını içerik
   farklarından ayır. Temiz kurulum kanıtı ve kalan platform sınırlılıklarını
   ekle. Zeynep'in güncel çıktı incelemesini ayrıca kaydet.
4. **Ayrı akran görevi** olarak Beyza, Ömer'in UI/çalıştırma paketini KAB06
   kapsamında incelemeli. Geliştirici ve kesim değişimi, H/R12/F6 etiketleri,
   model yokluğu ve indirme kökeni kontrol edilmeli.

V5-B veri paketinin hazırlanması için gözlem proxy'sinin etkinleşmesi gerekmez.
Son PR tarihi hâlen yalnız öneridir. Gerçek eğitim ve değerlendirme için
gözlem kapsamı ile Kişi 3'ün dönemsel veri entegrasyonu ayrıca çözülmelidir.

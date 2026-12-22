# KAB06 · UI ve çalıştırma paketi akran incelemesi

**23 Aralık 2026 · İnceleme rolü Kişi 1, Beyza Ayan · Uygulama sahibi Kişi 5, Ömer Faruk Bakırcı**

**Karar — CHANGES REQUIRED.** Kişi 1'in bu sürüm için incelemesi yapıldı.
Kişi ve kesim değişiminin gerçek akışa yansıması, pencere tarihleri, kimlik
kökeninin sunumu ve indirilen JSON'un kapsamı için düzeltme gerekiyor.
Gerçek uçtan uca kabul, Kişi 4'ün ayrılma hesabına da bağlı. İnceleme
Ömer'in kodunu değiştirmedi.

- İncelenen kod `7a3461f9809f560edd175c5a7efca4771a3107b5`.
  [Ortak PRD KAB06](prd/00_Ortak_PRD_1_3.md#L242),
  [Kişi 5 PRD §3–6](prd/05_Kisi_5_Oneri_Arayuz.md#L43) ve
  [kimlik sözleşmesi](contracts.md#L145) esas alındı.
- Yöntem, mevcut testler, Streamlit `AppTest` ile uygulama çalıştırma,
  yerel sunucu başlangıcı ve bileşenlere kontrollü girdi vermeyi kapsadı.
  Görsel tarayıcı yerleşimi, gerçek risk/öneri çıktısı ve eğitimli model
  başarısı bu incelemede doğrulanmadı.

## Çalıştırma kanıtı

[Temiz ortam](verification.md) ile depo kökünden kullanılan komutlar aşağıdadır.
Sunucu testinde yalnız geri döngü adresi dinlendi. Testin açtığı süreç bağlantı
denemesinden sonra durduruldu.

```powershell
$python = '.\artifacts\person1-v5-env\Scripts\python.exe'
& $python -X utf8 -I -B -m devrescue.pipeline --config config/default.json --check
& $python -I -B -m pytest -p no:cacheprovider -q -rs --tb=short tests/ui/test_ui_kab06.py
& $python -X utf8 -I -B -m streamlit run app.py --server.address=127.0.0.1 --server.headless=true --browser.gatherUsageStats=false --server.port=54895 --server.fileWatcherType=none
```

`pipeline --check` yapılandırma ve dosya varlığı için `scaffold_check_ok`
döndürdü. CLI yerel TCP bağlantısı kabul etti. Windows CP1254 çıktısında
`streamlit run --help` yukarı ok karakterinde `UnicodeEncodeError` verdi.
`-X utf8` ile yardım metni ve başlangıç çalıştı. Sistem ayarları değiştirilmedi.
[README](../README.md) başlangıç paketini anlatıyor. Gerçek akışa geçmek için
SHA dizini ve bağımlılıkların durumuna ilişkin adımlar eklenmeli.

[Üç KAB06 testi](../tests/ui/test_ui_kab06.py) **3 passed, 39,22 sn**.
`test_cache_key_changes_when_developer_cutoff_or_model_changes` anahtar
fonksiyonunu sınar. `test_exports_preserve_provenance_and_strip_nan_infinity_and_raw_emails`
sentetik dışa aktarımı sınar. `test_ui_fixture_mode_updates_on_developer_switch_and_never_fakes_rf_success`
arayüzde kişi değişimini ve eksik modeli sınar. Aşağıdaki ek kontroller
gerçek çağıran kodu ve farklı kesimi de kapsar.

## Gözlenen davranış

| Denetim | Sonuç ve sınır |
| --- | --- |
| Açık mod seçimi | Ham JSON bulundu. Varsayılan yapılandırmada `sha_reference_dir` bulunmadığı bildirildi. Sessiz sentetik geçiş olmadı. |
| Kişi değişimi | Sentetik elle seçimde `dev:d` ardından `dev:tech_only` seçildi. Başlık ve ayrılma sonucu güncellendi. Gerçek akışta aynı seçim iletilmiyor. |
| H/R12/F6 | Varsayılan C'de H arşiv başlangıcından, R12 2014-08-06'dan, F6 2015-02-06'dan 2015-08-06 UTC'ye uzanıyor. C değişimindeki hata aşağıda. |
| Geçmiş, hedef ve model | [RF sekmesi](../src/devrescue/ui/home.py#L370) 2015'in ilk altı ayındaki testi C sonrası ufuktan ayırıyor. Model yokken `MODEL_UNAVAILABLE` görüldü. Precision, Recall ve F1 gösterilmedi. Bu gözlem hedef kapsamının tamlığını kanıtlamaz. |
| Kapsam | Sentetik ayrılma uyarısı gösterildi. Gerçek metadata uyarılarıyla izole kalite bileşeni `unresolved_technical_records`, `unknown_module_coverage_affects_risk_interpretation` ve `rxjava_pr_comment_coverage_unverified` iletti. 29 modülün gerçek risk görünümü ayrılma aşamasında engellendi. |
| İndirmeler | [Üç düğme](../src/devrescue/ui/home.py#L391) risk ve öneri CSV'leriyle AnalysisBundle JSON'u üretir. `dev:d` için iki CSV'de birer satır, aynı run_id, kesim ve ilgili pencere başlangıçları doğrulandı. Gerçek `a_after=0` ve varsayımsal `a_potential=1` alanları sentetik senaryoda ayrı. JSON, pencereleri ve aktarılan iç içe kimlik kökenini korudu. |
| İç tablolar | `identity_map.csv`, `internal/comment_audit.csv` ve `internal/archive_only_sha.csv` için doğrudan indirme yok. Ayrıntılı kalite kayıtlarının JSON'a geçmesi ayrıca incelendi. |

## Bulgular ve yeniden kabul koşulları

### UI-01 · Yüksek · Kesim değişince pencere başlangıçları sabit kalıyor

[Sentetik veri](../src/devrescue/ui/fixture_data.py#L22) R12 ve F6
başlangıçlarını sabit tutuyor. `AppTest` içinde önizlemeyi açıp yapılandırma
alanına, depo kökü mutlak olarak belirtilmiş ve `analysis_cutoff` değeri
`2015-01-01T00:00:00Z` olan geçici bir kopya verildi. Oturum anahtarı
değişti. Hem pencere tablosuna giden veride hem indirilen JSON'da R12
`2014-08-06`, F6 `2015-02-06` ile başladı. F6 bitişten sonra başlıyor.
Beklenen başlangıçlar `2014-01-01` ve `2014-07-01`. Ömer pencere
başlangıçlarını seçilen UTC kesiminden türetmeli veya desteklenmeyen
kesimi açıkça reddetmeli. Ekran, metadata ve indirmeler aynı aralığı taşımalı.

### UI-02 · Yüksek · Gerçek seçim ve önbellek

[Gerçek çağrı](../src/devrescue/ui/home.py#L86) seçilen modu iletmiyor.
[Önbellek](../src/devrescue/ui/home.py#L109) kişi yerine `None`, kaynak,
ayar ve model özetleri yerine dosya yollarını kullanıyor. `Elle Seçim`
gerçek modda seçim kutusu üretmedi. İzole bileşen denemesinde
`assemble_analysis` çağrı sayacıyla değiştirildi. Yol ve C aynıyken
ikinci yapılandırmada `identity_policy=strict_historical` yapıldı.
İki çağrıda tek hesap görüldü ve seçim argümanları boştu.
[Orkestrasyon](../src/devrescue/orchestration.py#L204) bu argümanları destekliyor.

Ömer seçimi gerçek akışa bağlamalı. Manuel seçenekler H sosyal ve R12
teknik geliştiricilerinin birleşiminden gelmeli. Aynı yoldaki içerik,
model, kimlik referansı, kişi veya C değişimi sonuçları yenilemeli.

### UI-03 · Orta · Provenansın okunduğu alan

[Kalite bileşenine](../src/devrescue/ui/home.py#L218) gerçek paketin
`quality["identity_provenance"]` alanı ve metadata uyarıları, sentetik
AnalysisBundle taşıyıcısı içinde verildi. Ekran çağrıları kimlik politikası
için `belirtilmedi`, SHA sürümü ve `observed_until` için `-` üretti.
Bileşen düz alanları okuyor. Manifest özeti gösterilmiyor. JSON ise iç içe
alanları koruyor. Ömer sözleşme konumundan politika, tam sürüm, özet ve
kapsamı okumalı. `null` gözlem sonunu bilinmeyen kapsam olarak açıklamalı
ve `INCOMPLETE_HORIZON` bilgisini görünür tutmalı.

### UI-04 · Yüksek · Genel JSON'da ayrıntılı kalite kayıtları

[JSON üreticisi](../src/devrescue/ui/state.py#L69) bütün paketi alan adına
göre süzüyor. İzole sentetik denemede `quality.social_quarantine` içine
temsili kaynak konumu, sayısal hesap ve ham yazar anahtarı,
`quality.technical.unresolved_records` içine temsili SHA eklendi.
Ham yazar anahtarı ayıklandı. Kaynak konumu, sayısal hesap ve SHA işareti
JSON'da kaldı. Bu, iç alanların taşınabildiğini gösteriyor. Gerçek bir
kullanıcıya veri aktarımı veya fiziksel denetim dosyasının indirildiği
gözlenmedi. Ömer genel indirmede yalnız izin verilen özetleri ve provenansı
seçmeli. İç satırların dışarı çıkmadığı kalıcı bir testle doğrulanmalı.

## Ekip bağımlılığı ve tekrar

Gerçek modda yerel geçici yapılandırmaya `sha_reference_dir` olarak sabit
`sha-reference-v1` dizininin mutlak yolu verildi. Gerçek sağlayıcıdan sonra
[simulate_removal](../src/devrescue/risk/removal.py#L7) `ModuleNotReady`
döndürdü. Sorumlu Kişi 4, Elif Nur Aydın. Bu durumda sıfır indirme düğmesi
görüldü. Ömer'in seçim, pencere ve indirme düzeltmelerinden sonra gerçek
risk, eksik kapsam uyarıları ve iki farklı kesimdeki ekran ve indirmeler
yeniden sınanmalı. KAB06, KAB07, KAB08 ile G3/G4 için ekip kabulü açık.

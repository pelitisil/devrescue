# Kişi 2 gerçek teknik giriş ve birleşik akış kabulü

## Sonuç ve kapsam

Teknik giriş paketi PR #23 ile, aşağıda açıklanan path/modül düzeltmesi PR #24
ile develop'a birleşmiştir. PR #24 sonrası sonuçlar 3.464 katkı, 72 teknik
geliştirici, 56 modül ve 340 teknik kenardır. İlk paket incelemesinin tabanı
`aedd7c57ed7a39291db4fd5aeb956b2bfd0bee0e`, düzeltmenin birleştiği commit
`572c9d40b4f0a693c63f6d1296f3e084fd8ea66d` olarak korunur.

15 Aralık kontrolünde develop `efc312fb232c1f8822f7fcd7965c64d11a6aca25`,
birleşik sağlayıcının PR #25 başı ise
`cd95371b84abf76fd3d6371ba4fe8476f166fde0` idi. O incelemede PR #25 henüz
develop'a birleşmemişti. Sağlayıcı dalındaki teknik kabul kontrolleri aşağıda ayrı
kaydedilir; bu belge ML/RF veya yorum gözlem tamlığı kabulü değildir.

## Paket ve kaynak doğrulaması

- ZIP SHA256: `19fae44a610c7720e9ceafaf4f3135c4a916c542941bf24498516ee90536a291`.
- Paket manifest SHA256: `9f8c90c4518b3786998e3e178de9b4d551887ea68ee85f7f8306d71d2c5354ba`.
- Manifestteki beş payload dosyasının SHA256 ve bayt boyutları doğrulandı.
- Ham RxJava JSON SHA256: `26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c`.
- Kaynak manifest dosyası hash'i paketle aynı: `b3fc6dd493337fe01d1bb49926c946ea7d16bba1786dea7020114423868d054f`.
- SHA referansı sürümü `rxjava-sha-account-2026-12-06-v1`; referans manifest
  hash'i `7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852`.
- Doğrulanmış referans JSON/CSV alanları karşılaştırıldı.
- 3.015 kimlik ve 12.716 normalize dosya olayı, kaynak JSON ve sabit SHA
  referansından Kişi 1'in üreticileriyle yeniden oluşturulan kayıtlarla birebir aynı.
- 184 kanonik hesap; 2.718 matched_retrospective, 297 unmatched; çakışma 0.
- Tüm available_at değerleri null; observed_until null korunmuştur.

Kaynak arşiv ZIP'i ve kaydedilmiş Zenodo metadata dosyası bu oturumda yeniden
hash'lenmedi. Bu kontrol onları varmış gibi doğrulanmış saymaz. Yeni GitHub
hesap sorgusu yapılmadı; sabit referansın bağlantıları bağımsız gerçek kişi
etiketiyle yeniden doğrulanmış değildir.

## Bizim path/modül kusuru

Örnek: `rxjava-core/src/main/java/rx/{util => }/functions/Action.java`.
Brace açılımı `rx//functions` üretiyor; paket çıkarımı bunu `rx..functions`
olarak modüle dönüştürüyordu. Benzer durum `rx.` de üretiyordu.
Eski sonuçta bu iki geçersiz modül kimliğiyle 210 dosya olayı vardı:
178 mapped, 32 kimlik unresolved. Kusur teknik path/modül kodundadır;
Paketin kimlik/dosya kayıtları kaynakla doğru eşleşmektedir.

Düzeltme, brace açılımında bitişik / ayırıcılarını tek ayırıcıya indirir;
raw_path aynen saklanır. Yalnız bilinen tam yollar yeniden kurulur; kardeş
dosyalara/prefix'lere rename çıkarımı yapılmaz. Ayrıca düz bir Java yolunda
boş, . veya .. paket bileşeni kabul edilmez. Rename kanıtları bu doğru tam
yollarla eşleştiğinden zincirler de yeniden hesaplanır. Yeni farkın tamamı
yalnız iki modül adını metinde değiştirmekten ibaret değildir.

## Gerçek veri önce/sonra

| Ölçüm | PR #24 öncesi | PR #24 sonrası |
| --- | ---: | ---: |
| Modülü bilinen kapsam commit'i | 2.298 | 2.267 |
| Katkı üreten commit | 2.058 | 2.029 |
| Kapsamda katkısız commit | 240 | 238 |
| Tekil SHA-modül katkısı | 3.313 | 3.464 |
| Tarihsel teknik geliştirici | 72 | 72 |
| Tarihsel teknik modül | 58 | 56 |
| Tarihsel teknik kenar | 338 | 340 |
| Mapped dosya olayı | 9.932 | 9.798 |
| Excluded dosya olayı | 1.112 | 1.112 |
| Unresolved dosya olayı | 1.672 | 1.806 |
| Geçersiz paket kimliği taşıyan dosya olayı | 210 | 0 |

Doğru yol eşleşmeleri bazı geçmiş katkıları farklı modüllere taşırken yeniden
kullanılan yollardaki çelişkileri de görünür kılar. Daha çok katkı veya kaynak
rapordaki 56 sayısına yaklaşmak düzeltmenin amacı değildir. Kimliği çözülen
ancak modülü çözülemeyen commitler katkı üretmez. Kapsam commit'i paydası
modülü bilinen kayıtlarla sınırlıdır; bütün kaynak dosyaların kesin paydası
veya aynı sabit commit kohortu diye yorumlanamaz. Tarihsel kıyas için kaynak
raporun 95 geliştirici / 56 modül / 393 kenarıyla tam yeniden üretim yoktur.

Düzeltme sonrası unresolved nedenleri: 861 identity_unresolved,
512 ambiguous_source_scope, 296 rename_evidence_conflict, 137 rename_evidence_cycle.
Önceden kapsam belirsizliği 511 idi; doğru path zincirleri sonrası 512'dir.
Kayıtlar tahminle eşlenmez; nedenler ve kaynak konumları kalite raporundadır.

## Grafik ve zaman kabulü

H(C): 167 sosyal düğüm, 404 sosyal kenar, 72 teknik geliştirici, 56 modül,
340 teknik kenar. R12(C): 27 teknik geliştirici, 40 modül, 144 teknik kenar.
F6(C): 48 sosyal düğüm, 88 sosyal kenar, 14 teknik geliştirici, 15 modül,
53 teknik kenar. R12 sosyal alanları sözleşmedeki gibi boştur.

Dört ML cutoff'u ve C için teknik sağlayıcı ayrı ayrı çağrılmış; her çağrıda
H/R12/F6 üretilmiştir. Tarihsel sosyal düğüm evreni yalnız yorum uçları;
ML düğümleri sosyal uçlar ile teknik geliştiricilerin birleşimidir. Kenar
weights değerleri bağımsız SHA-modül sayımlarıyla eşittir. Katkı anahtarı
tekildir; katkılar cutoff öncesidir. Temiz yorum regresyonu beş kesimde
226 / 736 / 1489 / 1887 / 2409 olarak korunmuştur. Tüm pencereler [start,end).
Bu doğrulama Kişi 1'in nihai load_events/get_events_asof akışının kabulü
sayılmaz; teslim edilen girdiler ve mevcut üreticilerle yapılmıştır.

Dışa aktarım helper'ı ile gerçek contributions.csv, module_map.csv,
quality_report.json, H/R12/F6 snapshot JSON'ları ve dosya hash listesi üretildi.
İç teknik kalite dosyaları ekip içi denetim içindir. Kaynak manifesti,
partial durumu, referans provenansı ve kapsam uyarıları korunur.

## Testler ve teslim sınırı

PR #23'ün iki yeni modülü ve mevcut teknik/grafik testlerinden 265 test eski
kodla geçti. Path düzeltmesine 6 regresyon testi eklendi; toplam 271 test geçti.
Değişen kod/test ve doğrulama scriptinde Ruff temiz. Tam depo testleri burada
çalıştırılmadı; düzeltme güncel ekip checkout'unda ayrıca doğrulanmalıdır.

Beyza'nın orijinal teknik raporu eski tüketiciyle birebir yeniden üretildi.
Düzeltme birleşince rapordaki türetilmiş sayılar yeni tüketiciyle tekrar
üretilmeli/sürümlenmelidir. Orijinal giriş paketinin hash'i veya ham kayıtları
sessizce değiştirilmemelidir. Tam kaynak karşılaştırmalı paket doğrulayıcısı
eski quality_report'u yeni hesapla karşılaştırırken fark bildirebilir; bu
fark beklenen tüketici sürüm farkıdır ve gizlenmemelidir.

## Grubun üç kararı

1. Geçmiş F6 aday/özellik hesabıyla etiket ufku ayrı değerlendirilmeli.
   Yapısal, şema ve zaman doğrulamaları geçiyorsa partial girdiden gözlenen
   özellikler hesaplanabilir; kalite uyarıları korunur. Sadece status kontrolünü
   kaldırmak yeterli değildir. Risk/kapsama eksikliği kesin başarı diye sunulamaz.
   Nisanur/Ömer kendi tüketici ve sözleşme değişikliklerinin sahipleridir.
2. Tam SHA sürümü standarttır. Paket bunu zaten taşır. `v1` ile tam sürüm
   sessizce aynı sayılmamalı; tüketici/model kartı gerçek sürümü korumalıdır.
3. Son PR açılışının `2015-08-04T23:04:06Z` olduğu kaynakta doğrulandı; bu,
   PR yorumlarının o tarihe kadar eksiksiz toplandığının kanıtı değildir.
   Proxy kullanılırsa observed_until_verified null kalmalı; proxy tarihi,
   dayanağı ve completeness_assumed gibi ayrı bir nitelik açık taşınmalıdır.
   Eğitim ancak ekibin kayda aldığı bu varsayım altında, gözlenen arşivde
   etkileşim var/yok iddiasıyla sunulabilir; strict tam ufuk garantisi denmez.

Ek bulgu: Ham arşivde C anında/sonrasında 105 PR yorumu vardır; son yorum
`2016-04-14T06:22:44Z`. Dolayısıyla 'C sonrası hiç gözlenmedi' ifadesi yanlıştır.
Doğru ifade, ilgili hedef ufkun eksiksizliğinin doğrulanamadığıdır. Son yorum
zamanı da otomatik observed_until değildir. Negatif etiket ve RF eğitimi bu
Kişi 2 incelemesinde üretilmemiştir; observed_until=null değiştirilmemiştir.


## 15 Aralık 2026 — PR #25 teknik tüketici kabulü

### İncelenen sürüm ve değişiklik sınırı

PR #25'in `cd95371b84abf76fd3d6371ba4fe8476f166fde0` başı incelendi.
Önceden teknik olarak karşılaştırılan
`2fee12e7f96940a2575466223ade148ddf675e09` ile bu baş arasındaki değişiklikler
yalnız `docs/contracts.md` ve `docs/decisions.md` dosyalarındadır.
Sağlayıcı, teknik tüketici ve grafik kodu bu iki sürüm arasında değişmemiştir.

Önceki gerçek kaynak JSON ve sabit SHA referansı karşılaştırmasında beş
kesimin H/R12/F6 sayıları Kişi 2 referanslarıyla eşleşmişti. O koşuda kaynak
arşiv ZIP'i ve Zenodo metadata dosyası mevcut olmadığından tam
`verify_source_manifest` giriş denetimi çalıştırılmamış, yalnız kaynak JSON
hash'i ve SHA referansı doğrulanmıştı. Bu kısıt korunur. 15 Aralık koşusu
gerçek arşivin yeniden çalıştırılması veya tam kaynak manifest kabulü değildir.

### Bu koşuda çalıştırılan kontroller

Python 3.12 / Linux üzerinde PR #25 dosyalarıyla:

- `python -m pytest tests/data tests/graphs tests/integration -q`:
  **495 passed**.
- `python -m pytest -q`: **793 passed, 1 failed**.
- `python -m ruff check .`: **All checks passed**.

Veri testleri, birleşik sağlayıcının sentetik manifest doğrulamasını,
kesim sınırındaki olayların dışlanmasını, ayrı hedef yorumlarını, strict ve
retrospektif politikaların ayrımını, hesap çakışmalarını ve kalite/provenansın
korunmasını içerir. Gerçek veri dosyaları bu ortamda bulunmadığından bunlar
yeni bir gerçek veri tam yükleme kanıtı diye sunulmaz.

Tek başarısız test:
`tests/ml/test_artifacts.py::test_network_paths_are_not_loaded`.
Linux'ta Windows UNC yolu için beklenen "local filesystem" hata mesajı yerine
dosya bulunamadı mesajı dönmektedir. İlgili ML kodu ve test PR #25'te
değişmemiştir; bu bulgu teknik sağlayıcının değiştirdiği dosyalarda değildir.
Kişi 2 bu incelemede ML dosyalarını değiştirmemiştir. Tam depo yeşil kabulü
verilmemiştir.

### Kabul ve kalan bağımlılıklar

- Kişi 2 teknik tüketicisi ve H/R12/F6 arayüzü, incelenen sağlayıcı dalıyla
  uyumludur. Önceki gerçek veri karşılaştırmasının sürüm bağı korunmuştur.
- `partial`, çözülemeyen kimlik/modül uyarıları, tam SHA sürümü ve manifest
  hash'i taşınır. Eksik kenarlar gerçek ilişkisizlik kanıtı sayılmaz.
- `observed_until=null` ve `INCOMPLETE_HORIZON` korunur. Proxy kararı
  beklemektedir; bu inceleme yapay gözlem tarihi veya negatif etiket üretmez.
- PR #25'in develop'a birleşmesi ve birleşen sürümde son kontrol beklenir.
  Kişi 3'ün kontrollü partial kabulü, model kartı ve RF değerlendirmesi kendi
  kapsamındadır. Bu belge bunları tamamlanmış göstermez.


## 23 Aralık 2026 — Birleşen develop üzerinde teknik entegrasyon

Beklenen PR #25 ve Kişi 2'nin şema türü düzeltmesini içeren PR #28
develop'a birleşmiştir. Bu kontrol
`7a3461f9809f560edd175c5a7efca4771a3107b5` commitine sabitlenmiştir.

Python 3.12 / Linux üzerinde:

- `python -m pytest tests/data tests/graphs tests/integration -q`:
  **626 passed, 4 skipped**. Atlanan dört senaryo Windows NTFS junction
  testleridir; bu ortam için çalıştırılmış sayılmaz.
- `python -m ruff check .`: **All checks passed**.

Bu koşu birleşmiş sağlayıcı, teknik tüketici, H/R12/F6 grafik arayüzü ve
mevcut entegrasyon testlerinin uyumunu doğrular. PR #28 ile şema sürümü
tam sayı 3 olarak denetlenir; 3.0 dahil uyumsuz türler reddedilir.
Kişi 2'nin birleşik sağlayıcının develop'a gelmesini bekleyen teknik kod
entegrasyonu adımı bu kapsamda tamamlanmıştır.

Bu koşuda gerçek RxJava arşivi ve SHA referans dosyaları yeniden
yüklenmemiştir; önceki gerçek veri sayıları yeni bir gerçek veri koşusu
olarak sunulmaz. Tam pytest ve tam ürün/temiz kurulum kabulü yapılmamıştır.
Önceki paket ve hash kayıtları korunur.

Gözlem kapsamı kararı, gerçek negatif etiketler ve nihai RF deneyi ayrı
ekip bağımlılıklarıdır. `observed_until=null`, eksik kapsam uyarıları ve
`INCOMPLETE_HORIZON` sınırları geçerlidir. Bu teknik entegrasyon kabulü
onları tamamlanmış veya veri kapsamını eksiksiz ilan etmez.

# Kişi 2 gerçek teknik giriş kabulü — 13 Aralık 2026

## Sonuç ve kapsam

Beklenen girdi bağımlılığı gelmiştir. PR #23 develop'a birleşmiş; inceleme
`aedd7c57ed7a39291db4fd5aeb956b2bfd0bee0e` commitine sabitlenmiştir.
Girdi paketi ve mevcut tüketici sonuçları bağımsız olarak yeniden doğrulandı.
Gerçek veri kontrolünde Kişi 2 path/modül kodunda bir kusur bulundu ve dar bir
düzeltme adayı hazırlandı. Aşağıdaki yeni sonuçlar bu adaya aittir; develop'ta
henüz uygulanmış veya birleşmiş sayılmaz. Tam ML/RF kabulü değildir.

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

| Ölçüm | Mevcut develop | Düzeltme adayı |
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

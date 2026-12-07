# Teknik kaynak dışlama denetimi

## Kapsam

Kişi 2 PRD bölümler 4–5: build/doküman dosyalarını dışlama ve teknik kalite.
Bu düzeltme modül kapsamını genişletmez; kimlik çözümü, ortak sözleşme ve
diğer rollerin uygulamaları değiştirilmez.

## Bulgu ve düzeltme

Belirsiz kaynak prefix'leri altındaki bazı kaynak dışı dosyalar mevcut açık
dışlama desenlerinde bulunmadığından `ambiguous_source_scope` oluyordu:

- Java derleme çıktıları: `*.class`.
- İç içe IDE ayar dizinleri: `*/.settings/**`.
- Kök veya alt dizindeki `README.txt` dokümanları.

`config/modules/rules.json` içindeki dışlama desenleri tamamlandı. Eşleyici
algoritması, rename/olay zaman sınırları ve modül kimlikleri değiştirilmedi.
Template Java kaynakları ve perf/examples/spec kaynakları için kapsam
belirsizliği devam eder; bu düzeltme onları modüle atamaz.

## Gerçek veri sonucu

Cutoff: `2015-08-06T00:00:00Z`.
Ham kaynak SHA256:
`26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c`.
Her dosya olayı kendi UTC commit zamanı ile eşleyiciye verilmiştir.

| Durum | Düzeltme öncesi | Düzeltme sonrası |
| --- | ---: | ---: |
| mapped | 10.804 | 10.804 |
| excluded | 1.092 | 1.112 |
| unresolved | 820 | 800 |
| ambiguous_source_scope | 531 | 511 |

20 satır: 8 `.class`, 8 IDE `.prefs`, 4 `README.txt`. Bunlar dosya olayı
sayısıdır; tekil dosya veya commit sayısı değildir. Rename çelişkisi 113,
döngü 162, ters/eşit zaman zinciri 14 olarak kalır. Eşlenen katkılara yeni
modül veya geliştirici eklenmez. Önceki belgelerdeki 820, önceki kural
sürümünün doğrulama sonucudur; bu tablodaki 800 güncel filtre sonucudur.
Ek olarak zaten excluded olan 10 satırın yalnız gerekçe kodu ortak
`build_or_documentation_path` koduna dönüşür: 6 `non_java_core_path` ve
4 `non_source_path`. Böylece bu kod 1.050'den 1.080'e çıkar; toplam excluded
artışı yine yalnız 20'dir. `non_java_core_path` için 1 kayıt kalır.

## Kaynak kapsamı kararı gerektiren kalan kayıtlar

Kaynak proje raporu bölüm 3 Java paketleri, ana/test birleşimi ve
language-adaptors/rxjava-contrib alt projelerini tanımlar. Özel kaynak
köklerini tek tek sınıflandırmaz. Dosya yolu tek başına yeni bir kapsam
kararını veya kaynak rapordaki 56 modülün yeniden üretimini kanıtlamaz.

| Yol grubu | Kalan belirsiz dosya olayı |
| --- | ---: |
| src/perf (tarihsel kökler dahil) | 293 |
| src/examples (alt projeler dahil) | 170 |
| src/spec (alt projeler dahil) | 16 |
| rxjava-examples | 21 |
| template-client Java kaynakları | 9 |
| template-server Java kaynakları | 2 |
| Toplam | 511 |

Örnek/perf/spec kaynaklarını dahil etmek veya dışlamak bu düzeltmenin
parçası değildir. Ortak yöntem kararı verilene kadar unresolved kalırlar.
Silinen dosyayı ayırt eden status/change_type ham arşivde bulunmadığından
gerçek silme kabulünün kanıt sınırı da devam eder.

## Doğrulama

123 odaklı teknik test geçti; dokuz yeni parametrik örnek hem kaynak dışı
dosyaların dışlanmasını hem gerçek kaynakların belirsiz kalmasını denetler.
Yeni test dosyasında Ruff temiz. Tam depo testi, bu yama güncel ekip dalına
uygulandıktan sonra ayrıca çalıştırılmalıdır. Bu çalışma nihai SHA/as-of
entegrasyon kabulü değildir.

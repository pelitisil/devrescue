# V4 tarihsel olay teslimatı

Bu paket Kişi 1’in yerel denetim ve raporlama çıktısıdır. SNet
[Zenodo 15223467](https://zenodo.org/records/15223467) arşivini kullanır
(DOI 10.5281/zenodo.15223467, CC-BY-4.0). CSV’ler eğitim girdisi olarak
kullanılmaz. ML kesimlerinde [olay sağlayıcısı](event-provider.md) çağrılır.

## Üretim ve doğrulama

Depo kökünde projenin kurulu olduğu Python 3.12 ortamıyla çalıştırın.
Yapılandırmanın `project_root` alanı kaynak manifestini ve ham arşivi içeren
kökü göstermelidir. SHA dizini ve çıktı yolu komutu çalıştırdığınız dizine
göre çözülür. SHA dizininde sabit referansın manifest, JSON ve CSV dosyaları
bulunmalıdır. Komut yeni bir dizin ister ve var olan dizini değiştirmez.

```sh
python -m devrescue.data.event_exports --config config/default.json --sha-reference-dir ../devrescue-data-share/sha-reference-v1 --output-dir artifacts/person1-v4-fixed
```

Komut, çıktıların SHA256 değerlerini ve CSV satır sayılarını yeniden okur,
teknik manifest ile karşılaştırır ve sonunda `manifest.json` SHA256 değerini
yazdırır. Bu değeri paket dışında saklayın. Tamamlanmayan dizini teslim
etmeyin. Tekrar denemede yeni bir dizin kullanın. Aşağıdaki örnekte
`BEKLENEN_SHA256` yerine sakladığınız değeri yazın.

```sh
python -c "from pathlib import Path; from devrescue.data.event_exports import verify_delivery; verify_delivery(Path('artifacts/person1-v4-fixed'), 'BEKLENEN_SHA256')"
```

Aynı çalışma ağacında `--output-dir artifacts/person1-v4-fixed-repeat` ile tekrar
üretin. Her iki manifestin SHA256 değerleri eşleşmelidir. Çıktılar UTF-8,
satır sonları LF, zamanlar UTC ISO 8601 biçimindedir. CSV satır sayıları
başlığı içermez. Boş hücre ve JSON `null` bilinmeyen veya uygulanmayan
alanı, sayısal 0 ölçülen sıfırı gösterir.

### Doğrulamanın sınırları

1. **Bütünlük.** Paket dışında saklanan güvenilir SHA256 değeri ana manifesti
   sabitler. Değiştirilmiş bir paketin kendi içinden alınan yeni hash, eski
   teslimatla aynı içeriği taşıdığını kanıtlamaz.
2. **Yapı.** `verify_delivery` tüm dosyaları açmadan önce fiziksel dizin
   yapısını denetler. Teslimat kökü, manifest ve alt içerik için sembolik
   bağlantılar ve Windows junction bağlantıları, hedef paket içinde kalsa
   bile reddedilir. Doğrulama boyunca dizin sabit tutulmalıdır. Yalnız
   aşağıdaki 12 dosya, `internal/` ve `technical/` dizinleri kabul edilir.
   Okunacak yollar sürümün sabit listesinden gelir. Kimlik kapsamı ve
   kalite raporu bağlantıları, ana ve teknik manifest, CSV başlıkları,
   satır genişlikleri ve sayıları denetlenir. Teknik üretici kendi
   manifestine SHA256 yazar. Bayt boyutları ana manifest ve fiziksel dosya
   arasında karşılaştırılır. Alt manifestte de boyut varsa eşitlik aranır.
3. **Bilimsel doğrulama.** Hash ve biçim kontrolleri kimlik kararlarının,
   tarih sınırlarının veya ağ ölçümlerinin doğruluğunu tek başına göstermez.
   Bunlar için kaynak arşiv ve sabit SHA referansından olaylar yeniden
   üretilmeli ve satır düzeyinde karşılaştırılmalıdır.

## Kapsam ve dosyalar

Gerçek teslimat `retrospective_sha_standardization` politikası ve
C = `2015-08-06T00:00:00Z` kesimiyle sınırlıdır. `load_events` arşivi bir
kez yükler. `get_events_asof` kesimden önceki olayları birleştirir.
`build_analysis_context_from_asof` aynı sonuçtan H, R12 ve F6 üretir.
Aralıklar başlangıç dahil, bitiş hariçtir. H başlangıcındaki `null`
arşivin başlangıcını ifade eder.

| Dosya | Tanım |
| --- | --- |
| `developers.csv` | H’deki temiz yorum uçları ile katkı sahiplerinin birleşimi. `first_seen_at` iki uç için yorum zamanı ve katkı sahibi için commit zamanı arasındaki en erken gözlemdir. PR açılışı, hesap açılışı ve sözlük üyeliği ilk etkinlik sayılmaz. Doğrulanmış gösterim adı olmadığı için `display_name` boştur. |
| `comments.csv` | Her temiz `issue_comment` bir satırdır. Yön yorumcudan PR yazarına gider. Farklı yorumlar aynı çift üzerinde korunur. Resmî review dahil edilmez. |
| `identity_map.csv` | İç denetim için C öncesi dosya olayı olan SHA anahtarları ve C öncesi doğrudan sosyal kanıtlar. Kimlik kanıtı tek başına etkinlik oluşturmaz. |
| `internal/archive_only_sha.csv` | C öncesi normalize dosya olayı bulunmayan SHA referans satırları. Bu kayıtlar tarihsel katkıya dönüşmez. |
| `internal/comment_audit.csv` | Arşivdeki her yorum konumu, olay kimliği ve tek birincil karar. `kept` satırları temiz çıktıya, diğerleri dışlama ve karantina nedenlerine bağlanır. |
| `technical/` | Kişi 2’nin `export_technical_artifacts` işlevinin ürettiği `contributions.csv`, `module_map.csv`, `quality_report.json` ve `technical_artifacts.json`. As-of çalışma kimliği ve modül kurallarına ait teknik yapılandırma özeti kullanılır. |
| `quality_report.json` | Arşiv profili, karantina, satır mutabakatı, kesim kalitesi, H/R12/F6 özetleri ve teknik dosya bağlantıları. Modül bazında eksik kimlik aynı commit için farklı modüllerde sayılabilir. |
| `source_comparison.csv` | Ortak PRD 1.3 §3 üzerinden aktarılan 11 kaynak değeri ve güncel ölçümler. Fark güncel eksi referanstır. Teknik karşılaştırmalar kapsamla sınırlıdır. |
| `manifest.json` | Teslimat sürümü 1, ortak şema 3, kaynak ve referans bilgileri, kurallar, üretici sürümü, pencereler ve kendi dışındaki tüm dosyaların envanteri. |

## Kimlik kanıtları ve sınırlar

`direct_login` satırlarında PR sahibi için PR açılışı, yorumcu için yorum
zamanı `available_at` değeridir. Bu zaman yalnız doğrudan login gözlemine
aittir. Arşivdeki hesap alanlarının veya retrospektif eşlemenin o tarihte
bilindiğini göstermez. `verified` doğrudan kanıtın çözüldüğünü belirtir.
Kanonik uçlar ve çakışmalar sağlayıcının çözümleyicisinden gelir.
Dışlanan yorumun kimlik kanıtı da denetim için kalabilir. Aynı kanıt
farklı konumlarda görülürse `source_path` ile ayrılır. Sosyal satırlarda
SHA’ya özgü alanlar boştur.

Sosyal ve teknik kanıtlar aynı sayısal hesap için H(C) sözlüğündeki
kanonik adı taşır. Eski bir alias nedeniyle dışlanan hesapta bu ad korunur.
Sosyal kanıtın `reason_code` değeri `direct_login_excluded_bot` veya
`direct_login_excluded_ghost` olur. Doğrulanmış kimlik, analize katılma
izni vermez. Kanıtın özgün login anahtarı ve kaynak konumu korunur.
Yalnız login bilgisiyle eşlenen bir olay ucu, sayısal hesap bağlantısı
doğrulanamadığında kimlik denetiminde `unmatched` kalır.

Mevcut `reason_code` alanı bu ayrımı taşıdığı için dosya kümesi, CSV
sütunları, teslimat sürümü 1 ve ortak şema 3 korunur. Düzeltme öncesi ve
sonrası üretimler kaynak kodu hash’leri ve manifest hash’iyle ayırt edilir.

`github_commit_sha_reference` için konum, doğrulanmış referans dosyası
ve `identity_key` seçicisidir. Yalnız birebir SHA eşlemesi kullanılır.
`available_at` boştur. `observed_on` gün hassasiyetindeki 2026 gözlemidir.
`unmatched` ve `conflict` satırlarında geliştirici alanı boş kalır.
Kimlik, denetim ve teknik dosyaları genel UI indirmesine açmayın.

### Arşivdeki iki ek SHA

RxJava arşivindeki 3.015 SHA kaydının 3.013’ü C öncesi normalize dosya
olaylarına bağlıdır. Aşağıdaki iki kayıt `internal/archive_only_sha.csv`
içindedir. Konumlar sıfır tabanlıdır.

| SHA | Kaynak konumu | committer_date (UTC) |
| --- | --- | --- |
| `58c4a3d3d2e83bd39fbe989746e83ad07cd46363` | `$.commits[1594]` | `2014-01-15T07:31:01Z` |
| `ea575d0911b6b98b1b4ab537a97c6c56e26f96d9` | `$.commits[2127]` | `2013-09-26T01:40:18Z` |

Her ikisi de C öncesindedir ve `matched_retrospective` durumundadır.
Kaynak arşivde iki kaydın da `changes` listesi boş olduğundan normalize
dosya olayı üretilmez. Arşiv denetimi her iki kimliği de korur. Bu gözlem
gerçek Git geçmişindeki değişikliklerin içeriği hakkında kanıt sağlamaz.

Kaynak rapordaki 2480/2487 kaynak kod eşleşmesinin paydasıyla burada
modülü bilinen commitler içinden katkı üretenlerin paydası farklıdır.
Oran farkı boş bırakılır. Eşit modül sayısı aynı bileşimi kanıtlamaz.
R12 yalnız teknik etkinlik içerir. F6 sosyal düğümleri teknik izoleleri de
içerir. Sosyal ve teknik kesişim H kümelerinden hesaplanır.

`partial`, `observed_until=null`, `INCOMPLETE_HORIZON` ve
`rxjava_pr_comment_coverage_unverified` korunur. Arşiv sayımları geçmiş
özelliklere girmez. Kapsam proxy’si, negatif etiket ve RF eğitimi yoktur.

`code.head` üretim anındaki Git tabanıdır. `code.dirty` src, contracts ve
config kapsamındaki yerel farkları, `technical_consumer_commit` teknik
kod ve grafik dosyalarının son değişiklik commit’ini belirtir. Git bilgisi
olmayan kurulumda bu alanlar boş kalır. Her durumda üretici kaynak dosyaları
ve kullanılan kural dosyaları bayt düzeyinde SHA256 ile kaydedilir.
Bu teslimat PR #23 paketinden ve onun eski teknik kalite raporundan ayrıdır.

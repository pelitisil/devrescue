# Teknik modül eşleme — kanıtlı ilk parça

Bu parça Ortak PRD 1.3 ve Kişi 2 PRD bölüm 4'te açıkça tanımlanan iki modül
sınıfını uygular: çekirdek Java paketleri ile `language-adaptors` ve
`rxjava-contrib` alt projeleri. Ana ve test kaynakları aynı modülde birleşir;
alt proje kuralı Java paket kuralından önce gelir.

## Yerel veri kanıtı

`data/raw/ReactiveX-RxJava.json` dosyasının doğrulanmış SHA256 değeri
`26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c`'dir.
3.015 commit içindeki 12.716 dosya satırında 1.511 rename ifadesi vardır.
Profil, çekirdek için şu ana/test köklerini gösterir:

- `rxjava-core/src/{main,test}/java`
- `rxjava/src/{main,test}/java`
- `src/{main,test}/java`

Kökler prefix varsayımıyla topluca ilişkilendirilmez. Her rename satırının tam
`previous_path` → `current_path` çifti ayrı kanıttır. `available_at`, o satırı
taşıyan commitin UTC `committed_at` zamanıdır. Eşleme yalnız
`event_committed_at < available_at < cutoff` kanıtını uygular; kaynak olaydan
önceki rename, eşit sınır ve sonraki kanıt geçmişe taşınmaz.

Zincir tam yol eşitliğiyle yürür. Aynı kaynak yol için birden fazla hedef,
önceden görülmüş yola dönüş veya kronolojik olmayan devam bağlantısı varsa
eşleyici yol seçmez. Sonuç sırasıyla `rename_evidence_conflict`,
`rename_evidence_cycle` veya `rename_evidence_time_reversal` koduyla unresolved
kalır; özgün `raw_path`, commit SHA, olay zamanı, JSON kaynak konumu ve ilgili
kanıt kimlikleri korunur.

`586c69f...` commitindeki 391 rename satırının 220'si ana, 154'ü test Java
kökündedir. Kalan 15 `src/perf` satırı belirsiz kapsamdır; 2 satır normal
kaynak/build/doküman sınıflandırmasına bırakılır. `155860e...` commitindeki 387
satırın 218'i ana, 153'ü test Java kökünde, 16'sı belirsiz `src/perf`
kapsamındadır. Bu sayımlar config içinde kapsam ve istisna kanıtı olarak tutulur;
eşleyici bunlardan yeni dosyalar için prefix rename türetmez.

Alt projelerde gözlenen kaynak uzantıları Java, Scala, Clojure, Groovy, Ruby
ve Kotlin'dir. Alt proje kimliği aile ve doğrudan çocuk adını birlikte taşır;
böylece iki alt projedeki aynı Java paketi birleşmez. Build ve dokümantasyon
yolları açık dışlama sonucu üretir.

## Bilinçli olarak açık kalan kapsam

`src/spec`, `src/examples`, `src/perf`, `extensions/rxjava-swing`,
`template-client`, `template-server` ve `rxjava-examples` kaynak benzeri yollar
taşır; ancak yerel PRD metni bunları çekirdek paket ya da alt proje olarak
sınıflandırmaz. Kaynak raporun yöntem içeriği depoda bulunmadığından bu yollar
sessizce dışlanmaz. Eşleyici bunları `unresolved / ambiguous_source_scope`
olarak teknik kalite katmanına bırakır. Aynı tutum alt projelerin
`src/examples` ve `src/spec` kaynaklarına da uygulanır.

## Gerçek veri yeniden doğrulaması

2015-08-06T00:00:00Z tarihsel kesiminde 3.015 commit ve 12.716 dosya satırının
tamamı cutoff öncesindedir. Her eşleyici çağrısına ilgili commitin gerçek UTC
`committed_at` değeri `event_committed_at` olarak verilmiş ve 12.716 sonucun
tamamında aynı olay zamanının korunduğu doğrulanmıştır. 1.511 exact-path rename
kanıtı kullanılmıştır.

| Durum | Önceki doğrulama | Yeniden doğrulama | Fark |
| --- | ---: | ---: | ---: |
| mapped | 10.804 | 10.804 | 0 |
| excluded | 1.092 | 1.092 | 0 |
| unresolved | 820 | 820 | 0 |

| `reason_code` | Kayıt |
| --- | ---: |
| `java_package` | 8.816 |
| `subproject_source` | 1.988 |
| `build_or_documentation_path` | 1.050 |
| `non_java_core_path` | 7 |
| `non_source_path` | 4 |
| `non_source_subproject_path` | 31 |
| `ambiguous_source_scope` | 531 |
| `rename_evidence_conflict` | 113 |
| `rename_evidence_cycle` | 162 |
| `rename_evidence_time_reversal` | 14 |

Önceki sayılarla fark yoktur. Önceki gerçek-veri koşusu da her satıra gerçek UTC
olay zamanını geçirmişti; ayrıca bu arşivde cutoff anında veya sonrasında dosya
olayı yoktur. Bütün 820 unresolved kayıtta özgün `raw_path`, commit SHA, olay
zamanı ve JSON kaynak konumu korunmuştur. Eşlenen satırlarda 59 geçici modül
kimliği görülür. Bu sayılar katkı sayısı veya kaynak rapordaki nihai 56 modülün
yeniden üretimi değildir; kimlik aktarımı ve açık kapsam kararı tamamlanmadan o
karşılaştırma yapılmaz.

## Silinen dosya kanıtı sınırı

Gerçek arşivdeki 12.716 `commits[].changes[]` kaydının tamamı yalnız `file`,
`addition_count` ve `deletion_count` alanlarını taşır. `change_type`, `status`
veya kanıtlanmış `previous_path` alanı yoktur. `addition_count=0` ve
`deletion_count>0` olan 1.058 satır gözlenmiştir; ancak bu durum dosyanın
silindiğini değil, yalnız dosyada ekleme olmadan satır silindiğini de gösterebilir.
Bu satırlar silinmiş dosya diye sınıflandırılmaz ve `change_type` tahmin edilmez.

Dolayısıyla “silinen kaynak dosyası o tarihteki kanıtlı modülüne sayılır” kuralı
mevcut ham alanlarla gerçek silme kayıtları üzerinde doğrulanamaz. Eşleyici,
kanıtlanmış bir silme olayı ve özgün yolu sağlandığında olay zamanındaki yolu
eşleyebilir; fakat silme kanıtını kendisi üretmez. Ortak aktarımda güvenilir bir
silme durumu sağlanana kadar bu kabul maddesi açık bağımlılıktır.

Kişi 1'in ortak `raw_commit_files` ve kimlik aktarımı birleşmeden bu yardımcı
`technical.py` sağlayıcısına bağlanmaz. Bu dosya ağ isteği yapmaz, ham okuyucuyu
veya Kişi 1 kimlik kodunu geri çağırmaz.

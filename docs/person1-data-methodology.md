# RxJava’da geliştirici kimliklerinin çözümlenmesi ve tarihsel olayların hazırlanması

**Beyza Ayan · Kişi 1 — Veri ve Kimlik · V5-A · 18 Aralık 2026**

Bu çalışmada RxJava deposundaki çekme isteği (PR) yorumları ile kaynak kod
katkıları aynı geliştirici anahtarında birleştirildi. Sosyal ağda gözlem
birimi bir yorum, teknik ağda ise tekil bir commit–modül katkısıdır. Bu
ayrım, aynı kişilerin tekrarlanan yorumlarının ve birden çok dosyaya dokunan
commit'lerin ağ ağırlıklarına nasıl yansıdığını açıklar.

Sonuçlar `b830e4c` sürümündeki sağlayıcıya aittir. [Kabul kaydı](person1-acceptance.md)
testleri ve açık işleri, [Ortak PRD 1.3](prd/00_Ortak_PRD_1_3.md) ve
[Kişi 1 PRD 1.3](prd/01_Kisi_1_Veri_Kimlik.md) başlangıç gereksinimlerini tanımlar.
Kimlik kanıtları ve gözlem kapsamı için [karar kaydındaki](decisions.md)
9 ve 13 Aralık 2026 tarihli düzenlemeler esas alındı.

## 1. Veri kaynağı ve güvenilirlik

SNet'in *Measuring Software Resilience Using Socially Aware Truck Factor Estimation - Dataset*
başlıklı veri seti kullanıldı. [Zenodo kaydı 15223467](https://zenodo.org/records/15223467)
15 Nisan 2025 tarihinde CC-BY-4.0 lisansıyla yayımlandı.
[DOI 10.5281/zenodo.15223467](https://doi.org/10.5281/zenodo.15223467) veri setini tanımlar.
Yayın tarihi arşivin yayımlandığı günü gösterir. Analizde her olayın kendi
tarihsel zaman damgası kullanıldı.

Birincil olay kaynağı `dataset/output/ReactiveX-RxJava.json` dosyasıdır.
`dataset/truck_factors.json` yalnız depo düzeyinde referans sağlar. Bu dosyadan
kişi, katkı veya etiket türetilmedi. Çalışmaya başka depo ya da veri seti
eklenmedi. Önceden oluşturulan sabit SHA referansı, arşivde zaten bulunan
commit'lere ilişkin ayrı bir retrospektif kimlik kaynağıdır. Bu doğrulamada
yeni hesap sorgusu yapılmadı.

| Yerel denetim nesnesi | Boyut (bayt) | Yerel SHA256 |
| --- | ---: | --- |
| `dataset.zip` | 169.881.076 | `2c5c434d25a13f2e3944460c56ef2f6f92c95c8cb717396a6707ceadfc172d65` |
| `ReactiveX-RxJava.json` | 31.323.477 | `26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c` |
| `truck_factors.json` | 6.530 | `03ab8bd83e57372fe80a791f01d29f657e0a26d4ac76dca3c8d0932fb87c4b8b` |

[Kaynak manifestindeki](source_manifest.json) doğrulama kaydına göre canlı
Zenodo metadata isteği HTTP 429 ile sonuçlandı. Bu nedenle yayıncı bilgisi
için daha önce kaydedilen `data/raw/zenodo_metadata.json` kullanıldı.
ZIP'in boyutu ve yerelde hesaplanan MD5 değeri
`1a03c3add64b87e293cffe504ffa857e` kayıtlı yayıncı değerleriyle eşleşti.
Çıkarılan iki dosyanın baytları ZIP üyeleriyle ayrıca karşılaştırıldı.
Tablodaki SHA256 değerleri yerelde hesaplandı. Bu kontroller saklanan
kopyaların tutarlılığını gösterir. Canlı kaydın bugün aynı içeriği sunduğunu
veya arşivin tüm GitHub etkinliğini kapsadığını göstermez.

## 2. Ham veri çıkarımı

[Ham okuyucu](../src/devrescue/data/raw_io.py), UTF-8 JSON belgesinin kökünü
ve `prs`, `commits`, `issues` listelerini doğrular. Ham aşamada zaman veya bot
filtresi uygulamaz. [Alan sözlüğündeki](raw-field-dictionary.md) yollar gerçek
dosya ve okuyucu ile karşılaştırıldı. Aşağıda `[]` bir liste öğesini gösterir.

| Kaynak alanı | Kullanım |
| --- | --- |
| `$.prs[].id` | Dizeye çevrilen `pr_id`. Depo içi `number` ayrı bir alandır. |
| `$.prs[].created_by.username`, `$.prs[].created_by.id`, `$.prs[].created_at` | PR sahibi, sayısal hesap gözlemi ve açılış zamanı |
| `$.prs[].comments[].id` | Kaynak kimliğinden `issue_comment:<id>` olay anahtarı |
| `$.prs[].comments[].author.username`, `$.prs[].comments[].author.id` | Yorumcunun kullanıcı adı ve sayısal hesap gözlemi |
| `$.prs[].comments[].created_at` | Yorumun kendi UTC olay zamanı |
| `$.commits[].commit_hash`, `$.commits[].committer_date` | `commit_sha` ve `committed_at`. `author_date` yedek zaman olarak kullanılmaz. |
| `$.commits[].changes[].file` | Özgün dosya yolu veya yol değişikliği ifadesi. Aynı kayıttaki `addition_count` ve `deletion_count` satır sayılarıdır. |
| `$.prs[].commits[].commit_hash` | PR ile commit arasındaki üyelik kaydı. İç içe dosya listeleri katkı hesabına ikinci kez girmez. |

Arşivde **3.015 commit, 1.469 PR ve 1.044 issue** vardır. Ham okuyucunun
karantinaya aldığı satır sayısı 0'dır. PR koleksiyonundaki
5.645 yorumun türü `issue_comment` olarak kaydedildi. `$.issues[].comments[]`
içindeki 6.435 yorum ayrı tutuldu. `$.prs[].reviews[]` altında resmî inceleme
kaydı sayısı 0'dır. Bu sayı yalnız bu arşivde bulunan kayıtları ifade eder.

Üst düzey commit'lerden 12.716 dosya olayı çıkarıldı. PR içindeki 3.825 commit
kaydı ayrı ilişki girdisidir. Bunlara bağlı 24.787 değişiklik yalnız kaynak
profilinde sayıldı. Okuyucu dosya ifadesini `source_file`, ortak aktarım
`raw_path` alanında aynen saklar. `source_path` ise kaynak JSON'daki sıfır
tabanlı konumu gösterir. Bu ayrım, bir modül kararı değiştiğinde aynı
kaynak kaydına dönülmesini sağlar.

**PRD ile uygulama arasındaki sınır.** Ortak PRD §11, `previous_path` alanının
yalnız yeniden adlandırma yoksa boş kalmasını öngörür. Arşiv bağımsız bir
önceki yol veya değişiklik türü sunmaz. [Mevcut aktarım](../src/devrescue/data/technical_input.py)
`previous_path` ve `change_type` değerlerini `null` bırakır. Satır sayılarından
silme işlemi çıkarılmaz. Kişi 2'nin teknik tüketicisi yeniden adlandırma
kanıtını özgün yol ifadesinden çözümler. Boş alan tek başına yolun değişmediği
anlamına gelmez. Kaynak manifestindeki V1 dönemi aktarım notları tarihsel
kayıt olarak korunmuştur.

## 3. Tarihsel kesimler ve veri sızıntısı denetimi

Ana kesim **C = `2015-08-06T00:00:00Z`** olarak belirlendi. Böylece 5 Ağustos
UTC gününün tümü geçmişe dahildir. Zamanlar UTC'ye dönüştürülür. Her pencere
`[başlangıç, bitiş)` biçimindedir. Kesim anındaki olay geçmişe girmez ve bir
hedef dönemi varsa o dönemin ilk anına aittir.

[Birleşik sağlayıcı](event-provider.md) arşivi `load_events(config)` ile bir
kez yükler. Her kesim için `get_events_asof(clean_events, t)` ayrı çağrılır.
[Analiz bağlamı](../src/devrescue/context.py) o kesimin olaylarından üç görünüm üretir.

| Görünüm | Zaman aralığı | Kullanım |
| --- | --- | --- |
| H(t) | Arşiv başlangıcından t öncesine | Tarihsel sosyal ve teknik ağlar, geçmiş sosyal çiftler. Sosyal düğümler yalnız temiz yorum uçlarıdır. |
| R12(t) | `[t − 12 takvim ayı, t)` | Aktif teknik modüller ve katkıcılar, ayrılma öncesi katkı payları ve öneride teknik benzerlik. Sosyal alanlar boştur. |
| F6(t) | `[t − 6 takvim ayı, t)` | ML özellikleri. U6, bu sürede temiz yoruma katılan veya eşlenmiş teknik katkısı olan geliştiricilerin birleşimidir. Yalnız teknik etkinliği olanlar sosyal yönden izole düğüm olarak korunur. |

[Dönem yapılandırmasındaki](../config/splits.json) sınırların tümü UTC'dir.
Kesim t, özellik penceresinin bitişi ve hedefin başlangıcıdır.

| Dönem | Özellik başlangıcı | Kesim t | Hedef bitişi |
| --- | --- | --- | --- |
| Train A | `2013-01-01T00:00:00Z` | `2013-07-01T00:00:00Z` | `2014-01-01T00:00:00Z` |
| Train B | `2013-07-01T00:00:00Z` | `2014-01-01T00:00:00Z` | `2014-07-01T00:00:00Z` |
| Validation | `2014-01-01T00:00:00Z` | `2014-07-01T00:00:00Z` | `2015-01-01T00:00:00Z` |
| Test | `2014-07-01T00:00:00Z` | `2015-01-01T00:00:00Z` | `2015-07-01T00:00:00Z` |

`get_target_comments` gözlenen hedef yorumlarını ayrı seçer. Hedef yorumları
aday evrenini genişletemez. Geçmiş kesimler C anındaki CSV'lerden geriye doğru
kurulmaz. Bu dosyalar tarihsel çalışma ve denetim çıktılarıdır.

## 4. Kimlik çözümlemesi

### 4.1. Tarihsel kanıt politikası

`strict_historical` politikasında PR sahibinin doğrudan login kanıtı açılış
anında `pr:<pr_id>:owner`, yorumcunun kanıtı kendi yorum anında
`issue_comment:<id>:author` kimliğiyle temsil edilir. [Kimlik çözümleyicisi](../src/devrescue/data/identity.py)
geçerli bir `evidence_id` ve `available_at < t` koşulunu arar. Aynı kanıtın
tekrarları tekilleştirilir. Aynı kanıt kimliğinin çelişen sürümleri reddedilir.
Birbiriyle çelişen hesap iddiaları otomatik birleştirilmez. Profildeki sayısal
kimliğe bu zamanlardan hareketle yapay bir kullanılabilirlik tarihi verilmez.

Üst düzey commit'te Git yazarlık alanları vardır, ancak zaman damgalı bir
GitHub hesap bağlantısı yoktur. PR içindeki 3.825 kayıt 3.477 tekil SHA içerir.
Bunların 2.402'si üst düzeyde de yer alır. 135 PR'da birden fazla farklı ham
yazar çifti gözlenmiştir. Bir commit'in PR içinde yer alması, PR sahibinin
commit'i yazdığını veya bu ilişkinin hangi tarihte doğrulanabildiğini göstermez.
Tek yazarlı görünen PR'lar da bu gerekçeyle tanısal aday olarak kalır.

9 Aralık [karar kaydında](decisions.md) profil e-postasıyla doğrudan örtüşmenin
308/3.015 commit ile sınırlı olduğu ve tek yazarlı PR çıkarımında çakışmalar
görüldüğü belgelenmiştir. İsim veya e-posta benzerliğiyle ek hesap bağlantısı
üretilmedi. Bu arşivde katı politika sosyal login gözlemlerini kullanabilir,
ancak doğrulanmış zamansal commit–hesap eşlemesi bulunmadığı için teknik
katkıları bir hesaba atayamaz.

### 4.2. Sabit SHA referansıyla retrospektif standardizasyon

Ortak PRD 1.3 §4 ve Kişi 1 PRD §3'ün başlangıç kuralı tarihsel olarak
kullanılabilen kimlik kanıtlarını esas alır. Ekip 9 Aralık 2026'da PRD 1.4
sözleşme ekiyle teknik kimlik için `retrospective_sha_standardization`
politikasını kabul etti. 13 Aralık kaydı tam sürüm ve manifest özetinin
birlikte doğrulanmasını belirledi. Ortak veri şeması 3 olarak kaldı.

| Sabit referans | Değer |
| --- | --- |
| Sürüm | `rxjava-sha-account-2026-12-06-v1` |
| Manifest SHA256 | `7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852` |
| Gözlem günü | `2026-12-06` |
| Tarihsel erişilebilirlik | `available_at=null` |

[Referans okuyucusu](../src/devrescue/data/sha_reference.py) sabit manifesti
ve dosyalarını doğrular. Anahtar `commit:<sha>`, kanıt kimliği
`sha_ref:<tam_sürüm>:<sha>` biçimindedir. Yalnız ilgili SHA'ya ait hesap
kanıtı kullanılır. Sonuç aynı isim veya e-posta görülen başka SHA'lara
yayılmaz. Arşivdeki **3.015 SHA** için 2.718 `matched_retrospective`,
297 `unmatched` ve 0 `conflict` elde edildi. Eşleşmeyen ve çelişen kayıtlara
geliştirici atanmaz. Bu sayımlar bağımsız gerçek kişi doğrulama oranı ölçmez.

### 4.3. Kanonik hesap ve etkinlik

[Kanonik sözlük](../src/devrescue/data/canonical_identity.py) sayısal
`github_user_id` üzerinden bir kez oluşturulur ve tüm dönemlerde sabit kalır.
Sosyal gözlemler H(C) kapsamındaki PR sahiplerini ve yorumcuları içerir.
Adlandırma, temiz ağda etkinlik koşulundan önce yapılır.

1. Aynı login farklı sayısal hesaplara bağlanıyorsa veya aynı kaynak konumunda
   çelişen iddialar varsa ilgili kimlikler çakışma olarak ayrılır.
2. Uygun sosyal gözlemleri bulunan hesapta en güncel login seçilir. Eşit zamanda
   küçük harfe dönüştürülen login'lerin alfabetik olarak ilki kullanılır.
3. Sosyal arşivde hiç bulunmayan hesapta doğrulanmış SHA referansındaki
   `github_login` kullanılır. Sosyal kaydı olan fakat uygun login'i bulunmayan
   hesap bu yolla zorla eşleştirilmez.
4. Ortak anahtar `dev:<lowercase_login>` biçimindedir. Login değişikliklerinin
   kaynak kayıtları korunur. Hesap kimliği geçersiz veya eksikse yalnız login
   benzerliğiyle sayısal hesap doğrulanmaz.

Bir hesabın kimliğinin doğrulanması, analiz için uygunluğunu belirlemez.
Doğrulanmış eski bir login dışlama listesinde ise kanonik kimlik korunur,
sosyal kanıta `direct_login_excluded_bot` veya `direct_login_excluded_ghost`
yazılır. Teknik tarafta bu hesaba katkı atfedilmez. Dosya ve yol kanıtları
korunur. Böylece 184 kanonik hesap içinden yalnız geçerli etkinliği olan
173 hesap geliştirici evrenine girer.

**Yöntemin zaman sınırı.** Erken bir kesimin görünen kullanıcı adı, o kesimden
sonra fakat C öncesinde gözlenen bir login'e dayanabilir. Ayrıca sabit SHA
bağlantıları 2026'da gözlenmiştir. Bu yöntem aynı hesabı dönemler arasında
tutarlı izlemeyi sağlar. 2013–2015 yıllarında hangi hesap eşlemesinin o gün
bilindiğini yeniden kurmaz. Olay ve yeniden adlandırma sınırları her t için
ayrıca uygulanır.

## 5. Sosyal ağ temizliği

Bir yorumun yönü **yorumcu → PR sahibi** olarak tanımlandı. Bu ilişki PR
üzerindeki katılımı ölçer. Belirli bir mesaja yanıt verildiği, resmî kod
incelemesi yapıldığı veya bilgi aktarıldığı sonucu çıkarılamaz.

[Temizleme adımı](../src/devrescue/data/social.py) kaynak konumunu korur.
Okuyucu, sahibi eksik PR'ların yorumlarını ve bozuk kayıtları neden
koduyla karantinaya alır. Zaman, tür ve kaynak kimliği denetimlerinden
sonra aynı `event_id` ile tekrarlanan
özdeş yorumların tek bir örneği tutulur. Çelişkili tekrarlar karantinaya
ayrılır. Yorumcu ve PR sahibi çözümlenir, [hesap kuralları](../config/bots.json)
uygulanır ve kişinin kendi PR'ına yaptığı yorumlar çıkarılır. Bot benzeri
yazım tek başına dışlama gerekçesi oluşturmaz. Aynı iki hesap arasındaki
farklı yorum kimlikleri ayrı kalır.

| C kesimindeki birincil karar | Yorum satırı |
| --- | ---: |
| Kesim anında veya sonrasında | 105 |
| Bot | 1.494 |
| Ghost | 4 |
| Kendi PR'ına yorum | 1.633 |
| Tekrar veya çelişkili tekrar | 0 |
| Zamana yerleştirilemeyen | 0 |
| Temiz yorum | 2.409 |
| **Arşiv toplamı** | **5.645** |

Bu mutabakat güncel sağlayıcının `archive_comment_reconciliation` ve
`cutoff.social` alanları ile `internal/comment_audit.csv` üzerinden yapıldı.
Her kaynak satırının tek bir birincil kararı vardır. C öncesindeki 5.540
satırdan 3.131'i bot, ghost veya öz yorum gerekçesiyle çıkarıldı.
Kimlik tablosundaki beş ghost kanıtının dördü yorumcuya, biri PR sahibine
aittir. Yorum dışlamaları yalnız dört satırı sayar.

H(C) sosyal ağında **167 düğüm ve 404 yönlü kenar** vardır. Bir kenarın
ağırlığı aynı yöndeki temiz yorumların sayısıdır. ML için geçmiş bağ
aranırken iki yön aynı çift olarak ele alınır. Bu işlem C'de 351 tekil
yönsüz çift verir.

## 6. Teknik sağlayıcı bağlantısı

`get_events_asof`, Kişi 2'nin [teknik çözümleyicisini](../src/devrescue/data/technical.py)
`consume_technical_inputs` aracılığıyla çağırır. `resolve_technical_events`
dosya olaylarını, geçerli kimlikleri, kesimi ve modül kurallarını alır.
Kişi 1 sonuçtaki katkıları, modül haritasını ve kalite bilgisini sosyal
olaylarla birleştirir. Yol, kaynak kapsamı, paket, yeniden adlandırma ve
tekilleştirme kurallarının tek uygulaması Kişi 2'ye aittir.

| C kesiminde ölçüm birimi | Sonuç |
| --- | --- |
| Modülü bilinen kapsamdaki commit | 2.267 toplam, 2.029 katkı üreten, 238 katkısız |
| Tekil SHA–modül katkısı | 3.464 |
| H(C) teknik ağı | 72 geliştirici, 56 modül, 340 geliştirici–modül kenarı |
| Dosya olayı | 9.798 `mapped`, 1.112 `excluded`, 1.806 `unresolved` |
| Eksik kimlik bulunan modül | 29 |

Bir SHA aynı modülde birden fazla dosyayı değiştirdiğinde tek katkı sayılır.
Farklı modüllerde ayrı katkılar oluşur. Kenar ağırlığı geliştiricinin ilgili
modüldeki tekil commit sayısıdır. Bu nedenle dosya, commit, katkı ve kenar
sayıları farklıdır.

| Çözülemeyen dosya olayının nedeni | Sayı |
| --- | ---: |
| `identity_unresolved` | 861 |
| `ambiguous_source_scope` | 512 |
| `rename_evidence_conflict` | 296 |
| `rename_evidence_cycle` | 137 |
| **Toplam** | **1.806** |

`module_missing_identity` her modülde kimliği eksik tekil commit'leri sayar.
Aynı commit birden çok modüle girebildiği için küresel toplam için ayrıca
tekilleştirme gerekir. Modülü bilinmeyen kayıtlar tahminle dağıtılmaz.
[Ayrıntılı teknik yöntem](technical-events.md), [modül kuralları](technical-module-mapping.md)
ve [kapsam denetimi](technical-scope-audit.md) ayrı belgelenmiştir. Kapsam
denetimindeki ara sayımlar farklı bir işlem aşamasına aittir. Buradaki
değerler [PR #24 sonrası birleşik tüketici](technical-real-acceptance.md)
ile elde edilmiştir.

## 7. Yalnız arşivde kalan iki SHA

`identity_map.csv` içinde C öncesi dosya olayı bulunan 3.013 SHA için
2.716 eşleşen ve 297 eşleşmeyen kayıt vardır. Doğrudan sosyal kanıtların
7.009 satırı, 1.469 PR sahibi ve 5.540 yorumcu gözleminden oluşur.
Sosyal kanıtlar temizleme sırasında dışlanan hesapları da içerir.
Bu 10.022 satıra ek olarak `internal/archive_only_sha.csv` iki kaydı korur.

| SHA | Arşiv konumu | Commit zamanı (UTC) |
| --- | --- | --- |
| `58c4a3d3d2e83bd39fbe989746e83ad07cd46363` | `$.commits[1594]` | `2014-01-15T07:31:01Z` |
| `ea575d0911b6b98b1b4ab537a97c6c56e26f96d9` | `$.commits[2127]` | `2013-09-26T01:40:18Z` |

İki commit de C öncesindedir ve `matched_retrospective` olarak eşleşmiştir.
Kaynak arşivde `changes` listeleri boş olduğu için normalize dosya olayı
üretemezler. 3.015 ile 3.013 arasındaki fark kayıt kaybından kaynaklanmaz.
Bu gözlem gerçek Git geçmişinde söz konusu commit'lerin hiç değişiklik
içermediğini kanıtlamaz.

## 8. Geliştirici evreni

H(C)'de en az bir temiz yorumda yorumcu veya PR sahibi olarak yer alan
hesaplar S, en az bir teknik katkı üretenler T kümesini oluşturur.
İki küme kanonik geliştirici anahtarına göre kesiştirildi.

| Küme | Geliştirici |
| --- | ---: |
| Sosyal (S) | 167 |
| Teknik (T) | 72 |
| Her ikisinde (S ∩ T) | 66 |
| Yalnız sosyal | 101 |
| Yalnız teknik | 6 |
| **Birleşim (S ∪ T)** | **173** |

Birleşim 167 + 72 − 66 = 173'tür. Sözlükteki 11 hesap bu koşullarda etkinlik
üretmez. Yalnız kanıtı veya PR sahipliği olan bir hesabın ağa eklenmesi
etkinlik ölçümünü değiştirirdi. Bu tarihsel evren, F6 aday evreninden ve
arayüzün aktif teknik katkıcıları kullanan seçim listesinden ayrıdır.

`developers.csv` içinde `first_seen_at`, geliştiricinin temiz yoruma iki uçtan
herhangi biri olarak katıldığı zamanlar ile teknik katkılarının UTC commit
zamanları arasındaki en erken gözlemdir. PR açılışı tek başına etkinlik
sayılmaz. Bu alan GitHub hesabının açılış tarihini göstermez. Doğrulanabilir
gösterim adı bulunmadığında `display_name` boş bırakılır.

## 9. Kaynak sonuçlarla karşılaştırma

Özgün proje raporunun içeriğine bu incelemede doğrudan erişilemedi.
**Kaynak sütunu [Ortak PRD 1.3 §3](prd/00_Ortak_PRD_1_3.md) üzerinden
aktarılmıştır.** Güncel değerler doğrulanmış arşiv ve yerel sağlayıcıdan
hesaplandı. Fark, güncel sayıdan kaynak sayısının çıkarılmasıyla elde edildi.

| Ölçüm | Kaynak | Güncel | Fark | Kıyasın sınırı |
| --- | ---: | ---: | ---: | --- |
| Commit | 3.015 | 3.015 | 0 | Üst düzey kayıt |
| PR | 1.469 | 1.469 | 0 | PR koleksiyonu |
| Ham PR yorumu | 5.645 | 5.645 | 0 | PR altındaki yorumlar |
| Temiz yorum | 2.409 | 2.409 | 0 | Toplam sayı |
| Sosyal düğüm | 167 | 167 | 0 | Yorum uçları |
| Yönlü sosyal kenar | 404 | 404 | 0 | Sıralı çiftler |
| Teknik geliştirici | 95 | 72 | −23 | Hesap ve katkı koşulları |
| Teknik modül | 56 | 56 | 0 | Modül üyelikleri ayrıca karşılaştırılmalı |
| Teknik kenar | 393 | 340 | −53 | Geliştirici–modül çiftleri |
| Ortak geliştirici | 91 | 66 | −25 | İki tarihsel kümenin kesişimi |
| Kaynak commit eşleşmesi / güncel katkı üreten commit | 2.480/2.487 | 2.029/2.267 | — | Paydalar ve başarı tanımları farklı |

Toplamların eşitliği tek tek üyelerin aynı olduğunu kanıtlamaz. Güncel
teknik sayımda bir geliştirici için hem kullanılabilir hesap bağlantısı hem
çözümlenmiş modül gerekir. Arşivdeki 297 eşleşmeyen SHA bütün commit'lere,
238 katkısız commit ise modülü bilinen kapsama aittir. Bu iki sayının farkı
kaynak rapordaki geliştirici farkına doğrudan atanamaz.

Kuralların etkisine ilişkin yerel bir örnek [PR #24 düzeltmesidir](technical-real-acceptance.md).
Boş yol bileşenlerinin düzeltilmesiyle teknik modül sayısı 58'den 56'ya,
kapsam commit'i 2.298'den 2.267'ye değişirken tekil katkılar 3.313'ten
3.464'e çıktı. Bu örnek yol ve kapsam kararlarının sayımları etkilediğini
gösterir. Özgün raporun satır düzeyindeki kimlik ve modül kararları olmadan
farkların nedenleri bütünüyle ayrıştırılamaz. 2.480/2.487 ile 2.029/2.267
aynı örneklem üzerinde ölçülmüş iki doğruluk oranı olarak karşılaştırılamaz.

## 10. ML veri sağlayıcısı entegrasyonu

Her t için [aday üreticisi](../src/devrescue/ml/candidates.py) U6'daki farklı
hesapların sırasız çiftlerini oluşturur. H(t) içinde iki yönden en az birinde
sosyal bağ kurmuş çiftler elenir. Son altı ayda görünmeyen eski bir bağ da
elemeye dahildir. Örneğin C'deki 48 aktif geliştirici 1.128 olası çift verir.
H(C)'deki 351 yönsüz çiftin yalnız 107'sinin iki ucu da bu evrendedir.
Geriye 1.021 aday kalır.

| Kesim | Geçmiş yorum | Gözlenen hedef yorum | Teknik katkı | U6 | Aday çift | Özellik değeri |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train A | 226 | 510 | 445 | 25 | 261 | 1.566 |
| Train B | 736 | 753 | 1.212 | 49 | 1.072 | 6.432 |
| Validation | 1.489 | 398 | 2.500 | 70 | 2.262 | 13.572 |
| Test | 1.887 | 464 | 3.143 | 59 | 1.582 | 9.492 |
| C | 2.409 | — | 3.464 | 48 | 1.021 | 6.126 |

Geçmiş yorum ve katkı sütunları H(t) toplamlarıdır. [Altı özellik](../src/devrescue/ml/features.py)
F6(t) üzerinden hesaplandı. Bunlar ortak komşu sayısı, Jaccard benzerliği,
ortak modül sayısı, teknik kosinüs benzerliği ve iki normalize sosyal
derecenin küçük ve büyük değerleridir. C için hedef dönemi tanımlanmadı.

Dört tarihsel dönemde **5.177 aday** vardır. C dahil **6.198 dönem–çift
gözlemi** ve **37.188 özellik değeri** elde edildi. Bir çift farklı kesimlerde
tekrar aday olabilir. Bu toplamlar etiketlenmiş örnek sayısını veya Random
Forest (RF) başarısını ölçmez. Hedef yorumları da aynı çifte ait birden
çok yorumu içerebilir.

Birleşik entegrasyon kontrolünde her kesim için bellekteki kopyadan t
anındaki ve sonrasındaki yorumlar, sosyal profil gözlemleri ve dosya olayları
çıkarıldı. Sabit H(C) kimlik sözlüğü ve SHA referansı korundu. Yeniden
hesaplanan geçmiş olaylar, H/R12/F6 grafikleri, geçmiş çiftler, aday sırası
ve altı özellik beş kesimde de ilk sonuçlarla aynı kaldı. Bu deney olay
sızıntısını sınar. Sabit kimlik sözlüğünün tarihsel erişilebilirliğini sınamaz.

PR #22 ve #26 ile gelen kontrollerde tam SHA sürümü ve manifest SHA256
uyumu doğrulandı. `partial` girdiler şema, UTC penceresi, grafik yapısı ve
ilgili geçmiş bağ denetimlerinden geçince kabul edildi. `error` ve
`unsupported` reddedildi. Skorlama ayrıca geçerli model ve uyumlu kimlik
kökeni gerektirir. [Birleşik kabul kaydı](person1-acceptance.md) gerçek veri
kontrolleriyle sentetik model testlerini ayrı gösterir.

## 11. Yorumlama sınırları

- **Hedef gözlemi.** `observed_until=null`, `label_horizon_status=INCOMPLETE_HORIZON`,
  `status=partial` ve `rxjava_pr_comment_coverage_unverified` korunur.
  Son PR `2015-08-04T23:04:06Z` anında açılmış, son PR yorumu
  `2016-04-14T06:22:44Z` anında yazılmıştır. C ve sonrasında 105 ham yorum
  bulunması kesintisiz toplama kanıtı sağlamaz. Son PR tarihini kapsam
  göstergesi olarak kullanma önerisi karara bağlanmadı ve uygulanmadı.
- **Kimlik ve kapsam.** 2026 gözlemiyle sabitlenen eşlemeler tarihsel olarak
  bilinebilir kabul edilemez. İki SHA'nın arşivde dosya olayı yoktur. Teknik
  kapsam eksiktir. Özgün raporla teknik karşılaştırma §9'daki koşullarla sınırlıdır.
- **Eksik teknik gözlem.** C'deki U6 kümesinde 48 hesabın 14'ünde F6 teknik
  katkısı gözlendi. Diğer 34 hesabın boş vektörü kosinüs hesabında sıfır
  verebilir. Bu, gerçek dünyada hiç katkı bulunmadığını kanıtlamaz.
  `coverage_complete=false`, modül bazlı eksikler ve teknik uyarılar özellik
  değerleriyle birlikte analiz bağlamından okunmalıdır.
- **Eğitim sınırı.** Gözlenmeyen etkileşim kesin negatif sayılmadı.
  `build_temporal_dataset` bağlantısı henüz hazır değildir. Gerçek negatif
  etiketler, tamamlanmış zamansal eğitim veri kümesi, RF eğitimi ve
  değerlendirmesi bu aşamada üretilmedi.

## 12. Yeniden üretilebilirlik ve veri güvenliği

[Sağlayıcı kılavuzu](event-provider.md) yerel yapılandırmayı,
[çıktı kılavuzu](event-exports.md) dosyaları ve doğrulama komutunu tanımlar.
Kaynak manifesti SHA256 değeri
`b3fc6dd493337fe01d1bb49926c946ea7d16bba1786dea7020114423868d054f`
ile §4'teki SHA referans manifestinin özeti farklı nesneleri sabitler.
Yapılandırma, [kimlik](../config/identity/rules.json), [bot](../config/bots.json)
ve [modül kuralları](../config/modules/rules.json), UTC pencereleri, teknik
tüketici sürümü, Git tabanı, çalışma ağacı durumu ve üretici dosya özetleri
aynı çalışmaya bağlanır. Yerel değişiklik varsa tek başına HEAD üreticiyi tanımlamaz.

1. **Bayt bütünlüğü.** Güvenilir ve paket dışında saklanmış SHA256 ile ana
   manifest doğrulanır. Her çıktının özeti ve boyutu tekrar hesaplanır.
   Tekrarlı üretimlerde ayrı, yeni dizinler kullanılır.
2. **Yapısal doğrulama.** [Doğrulayıcı](../src/devrescue/data/event_exports.py)
   içerik okumadan önce sabit paket ağacını inceler. Kök, alt dizinler,
   manifest ve dosyalardaki symlink ve Windows junction bağlantılarını
   reddeder. Gerekli 12 dosya, dosya referansları, sürümler, teknik alt
   manifest, CSV sütunları, satır genişlikleri ve sayıları karşılaştırılır.
3. **Bilimsel doğrulama.** Kaynak kayıtlarından kesimler yeniden kurulur.
   Kimlik ve dışlama kararları, tarih sınırları, katkı anahtarları, grafikler
   ve özellikler denetlenir. Hash eşitliği tek başına bu kararları doğrulamaz.

Ham arşivler ve büyük yerel teslimatlar GitHub'a eklenmez. Ham e-posta ve
gereksiz kişisel alanlar genel çıktılara taşınmaz. Kimlik haritası, iç denetim
ve teknik dosyalar genel UI indirmesine açılmaz. Mevcut paketler kendi
üretim sürümleri ve bağımsız özetleriyle korunur. Temiz kurulum ve yeni
fiziksel üretim belge commit'inden sonraki V5-B çalışmasına bırakılmıştır.

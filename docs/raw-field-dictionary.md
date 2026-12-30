# SNet RxJava ham alan sözlüğü

V1 · Ortak PRD 1.3 §3, §5, §11–12 ve Kişi 1 PRD 1.3 §2–4 · Şema 3.
Kaynak [SNet / Zenodo 15223467](https://zenodo.org/records/15223467).
Dosya kökeni, boyutlar, checksum ve dönüşüm tercihleri [kaynak manifestinde](source_manifest.json) kayıtlıdır.

## Kaynak koleksiyonları

`ReactiveX-RxJava.json` UTF-8 bir JSON nesnesidir. Kök alanları
`prs`, `commits` ve `issues` listedir. Okuyucu, alan değerlerinden önce bu yapıyı
doğrular. Sayılar ana dosyanın bütün kayıtları üzerinden ölçülmüştür.

| Koleksiyon | Ham kayıt | Kullanım |
| --- | ---: | --- |
| `prs[]` | 1.469 | PR kimliği, PR sahibi ve alt olayların bağlamı |
| `prs[].comments[]` | 5.645 | Ham sosyal olaylar, 213 PR’da boş liste |
| `prs[].reviews[]` | 0 | Kaynak kapsama sayımı, her PR’da boş liste |
| `prs[].requested_reviewers[]` | 0 | Profil bilgisi, V1 dönüşümü kullanmaz |
| `prs[].commits[]` | 3.825 | Ayrı kaynak PR–commit ilişkisi, 3 PR’da boş liste |
| `prs[].commits[].changes[]` | 24.787 | Yalnız kaynak profili, 13 iç içe commit’te boş liste |
| `commits[]` | 3.015 | Üst düzey commit ve yazar bilgisi |
| `commits[].changes[]` | 12.716 | Ham dosya olayının kaynağı, 2 commit’te boş liste |
| `issues[]` / `issues[].comments[]` | 1.044 / 6.435 | Kaynak profili, PR sosyal olaylarına katılmaz |

## PR ve yorum alanları

Aşağıdaki V1 giriş alanlarının gerçek dosyada eksik veya `null` örneği
gözlenmedi. Test girdisinde veya başka bir arşiv kopyasında gerekli alan geçersiz
olursa okuyucu kaynak konumunu ve nedenini karantinaya kaydeder.

| Kaynak yolu | Tür | Sözleşme ve V1 davranışı |
| --- | --- | --- |
| `prs[].id` | Pozitif tamsayı | `pr_id = str(id)`. Gözlenen 1.469 değer tekil. |
| `prs[].number` | Tamsayı | Depo içi PR numarası, 1.469 değer tekil. Kimlik üretiminde kullanılmaz. |
| `prs[].created_by.username` | Boş olmayan dize | `raw_author_key = login:<username>`. Özgün login yazımı korunur. |
| `prs[].created_by.id` | Pozitif tamsayı | `PullRequestOwner.github_account_id` içinde arşiv hesap ID’si ve alanın JSON yolu. |
| `prs[].comments[].id` | Pozitif tamsayı | `event_id = issue_comment:<id>`. Kaynak ID de ayrı tutulur. 5.645 değer tekil. |
| `prs[].comments` | Nesne listesi | Koleksiyondan `comment_kind = issue_comment` türetilir. |
| `prs[].comments[].author.username` | Boş olmayan dize | `raw_commenter_key = login:<username>`. |
| `prs[].comments[].author.id` | Pozitif tamsayı | `CommenterObservation.github_account_id` içinde arşiv hesap ID’si ve alanın JSON yolu. |
| `prs[].comments[].created_at` | Tarih dizesi | `created_at`. UTC’ye çevrilir. |
| `prs[].created_at` | Tarih dizesi | PR açılış zamanı. Yorum olay zamanı ve V1 kimlik kanıt zamanı için kullanılmaz. |
| Kaynak dosya ve liste konumları | Türetilmiş dize | Sonuçtaki kaynak dosya ve sıfır tabanlı JSON yolu, örneğin `$.prs[0].comments[1]`. |

PR ve issue nesneleri ayrıca `title`, `body` dizelerini, `labels` dize
listesini, `assignees` profil listesini ve `assignee` profil nesnesini taşır.
`assignee` PR’ların 1.465’inde, issue’ların 972’sinde `null`. PR’a özgü
`changed_files`, `additions`, `deletions` tamsayı özetlerdir. Yorum `body`
alanı dizedir. Bu alanlar V1 olay dönüşümünde kullanılmaz.

`created_by`, yorum `author` ve atanan kullanıcı profilleri `id` (tamsayı),
`username`, `created_at`, `blog_url` (dize) ile `name`, `email`,
`company`, `location`, `bio` (dize veya `null`) ve `contributions`
(gözlenen değer `null`) taşır. PR sahibi `name` ve `email` alanları sırasıyla
40 ve 1.147 kayıtta, PR yorumcusu profillerinde 242 ve 3.507 kayıtta `null`.
Loginlerin dolu olması nedeniyle profil alanlarındaki bu eksikler ham yorum olayını
engellemez. Sosyal olay ve strict kimlik çözümlemesi `username` kullanmaya devam eder.

Ham hesap gözlemi, `value`, `source_path` ve `status` alanlarını taşır.
Eksik, null ve geçersiz ID durumları sırasıyla `missing`, `null` ve `invalid` olarak
kaydedilir. Bu üç durumda `value` boştur ve olay karantinası tetiklenmez.
Geçerli profil ID’si `valid` durumuyla saklanır. Özgün login, gözlemin
`raw_author_key` alanında kalır. PR sahibinin ID’si her yorumda tekrar saklanmaz.
Arşiv profilindeki ID için tarihsel `available_at` türetilmez.

## Commit ve dosya değişikliği alanları

| Kaynak yolu | Tür | Sözleşme ve V1 davranışı |
| --- | --- | --- |
| `commits[].commit_hash` | Boş olmayan dize | `commit_sha`. Üst düzey 3.015 SHA tekil. |
| `commits[].committer_date` | Tarih dizesi | `committed_at`. UTC’ye çevrilir. Yedek alan kullanılmaz. |
| `commits[].author_date` | Tarih dizesi | Profilde karşılaştırılır. Çıkarım zamanını belirlemez. |
| `commits[].author_name`, `.author_email` | Boş olmayan dizeler | Kaynak yazarlık alanları korunur. `raw_author_key` tanımı kimlik çalışmasında sabitlenir. |
| `commits[].changes[].file` | Boş olmayan dize | Özgün ifade ortak aktarımda `raw_path` olarak korunacak. Mevcut V1 ara girdisi aynı ifadeyi `source_file` alanında saklıyor. |
| `commits[].changes[].addition_count`, `.deletion_count` | Negatif olmayan tamsayılar | V1 ara girdisinde kaynak sayımları. `change_type` bunlardan tahmin edilmez. |
| `prs[].commits[].commit_hash`, `.author_name`, `.author_email` | Boş olmayan dizeler | PR ID, PR sahibi anahtarı ve JSON konumuyla ayrı ilişki girdisi. `identity_map` üretilmez. |

Kök commitlerin `tree_hash`, `committer_name`, `committer_email`, `subject`
ve `body` alanları dize. PR içi commitler aynı anahtarları taşır ve `body`
bu koleksiyonun tamamında `null`. Bu alanlar, PR içi commitlerin tarihleri ve
dosya listeleri V1 olay çıkarımında kullanılmaz. Özgün kaynak konumu iç içe commit
kaydına geri dönmeyi sağlar.

PR içi 3.825 kayıtta 3.477 tekil SHA var. Üst düzey koleksiyonla 2.402 SHA ortak,
613 SHA yalnız üst düzeyde ve 1.075 SHA yalnız PR içinde. 135 PR birden çok
ham (ad, e-posta) yazar çifti içeriyor. SHA üyeliği tek başına PR sahibinin
commit yazarı olduğunu veya bu bağın belirli bir tarihte bilindiğini kanıtlamaz.
V2’de kanıt kimliği, `available_at`, çakışma ve kanonik `dev:<küçük harfli login>`
kuralları gerekir. Ham e-posta ve adlar yerel okuyucu sonucunda kalır.

### Dosya aktarımı için kesinleşen ve açık kararlar

1. Rename ayrıştırma, modül eşleme ve commit–modül tekilleştirme Kişi 2’nin
   `technical.py` modülüne aittir. Teknik dönüşüm yalnız cutoff öncesi kanıtı
   kullanır. İki kaynak biçimi
   `src/{main => test}/java/...` ve `operators.html => operators.md`.
   Üst düzeyde 1.511 `=>` içeren satırın 1.509’u parantezli, 2’si düz.
2. Ortak `raw_commit_files` aktarımı henüz hazır değil. Ayrıştırılmamış rename
   girdilerinde `previous_path` temsili ortak onay bekliyor.
3. Kanıtlanamayan `change_type` için tercih `null`. Ortak sözleşme ve teknik
   tüketici uyumu doğrulama bekliyor.
4. Kişi 2 ile kararlaştırılan zaman alanı `committer_date`. Okuyucu bu alanı
   UTC’ye dönüştürür ve yedek tarih kullanmaz.
   Kök koleksiyonda `author_date` ile `committer_date` 542 kayıtta farklı anlar.

## Zaman ve veri kalitesi

PR açılış ve yorum zamanı saniye hassasiyetli `YYYY-MM-DDTHH:MM:SSZ`.
Üst düzey commit yazar/committer zamanlarında `Z` ve `±HH:MM` görülür.
PR içi commit zamanları `Z` biçimindedir. V1 çıkarılan zamanları ofsetli
ISO 8601 olarak doğrular ve UTC `datetime` değerine dönüştürür. Tarihsel
kesim `2015-08-06T00:00:00Z` ve geçmiş için sınır dışlayıcıdır.
Ham okuma bütün zamanları, tekrarları, bot/ghost’u ve self-loop’ları korur.

Üç boş kök liste geçerli sıfır veri olarak okunur. Okunamayan dosya veya geçersiz
kök yapı `RawInputError` verir. Tekil hatalı kayıt ve geçersiz iç liste, kaynak
JSON yolu ve neden koduyla `partial` durumuna yol açar. Ebeveyn PR/commit alanı
geçersizse ona bağlı satırlar ham sayıya dahildir (liste okunabiliyorsa).
Eksik veya geçersiz PR sahibi olan her yorum kendi kaynak yoluyla, varsa
sayısal kaynak yorum kimliğiyle ve neden koduyla bir kez karantinaya kaydedilir.
`comment_counts` ham, çıkarılan, dışlanan ve karantinaya alınan yorum sayılarını
verir. Ham okumada dışlanan yorumların tamamı karantinadadır.
PR içi review listesi yalnız sayılır. `read_raw_input` durumu ham çıkarıma aittir.
`load_events` birleşik veri hazır olana kadar `ModuleNotReady` verir.

## Kaynak raporla karşılaştırma

| Ölçüm | Kaynak rapor | Yerel ölçüm |
| --- | ---: | ---: |
| Ham commit / PR / PR yorumu | 3.015 / 1.469 / 5.645 | 3.015 / 1.469 / 5.645 |
| Resmî review / kesimden sonraki yorum | 0 / 105 | 0 / 105 (kesim anında 0) |
| Tarihsel sosyal yorum / geliştirici / yönlü kenar | 2.409 / 167 / 404 | Önceki doğrudan-login tanısal ölçümü aynı. |
| Teknik geliştirici / modül / kenar | 95 / 56 / 393 | Bu pakette ölçülmedi. |
| Ortak geliştirici / kaynak commit kimlik eşleşmesi | 91 / 2.480 doğrulanmış, 2.487 kaynak commit | Bu pakette ölçülmedi. |

Tanısal sosyal ölçüm, ham okuma sonrasında kesim, doğrulanmış iki sosyal hesap
ve self-loop ölçütleriyle ayrı yapılmıştır. Sosyal temizlik ve teknik
normalleştirme bu paketin çıktısı değildir.
[Kaynak proje raporu, bölüm 2](https://docs.google.com/document/d/18LZqdbXTEM29T6VsJeZ4plWFUUA_8t2V/edit).

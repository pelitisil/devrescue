# Birleşik olay sağlayıcısı

`load_events(config)`, doğrulanmış RxJava arşivinden ham olayları bir kez çıkarır.
`get_events_asof(bundle, cutoff)`, aynı girdiden UTC kesimine özel sosyal ve
teknik olayları hazırlar. Olay sınırı hariç üst sınırdır. Ortak paketlerin şema
sürümü 3’tür.

## Yerel yapılandırma

`config/default.json` dosyasının bir yerel kopyasını oluşturun. Kopyayı
`config/` altında tutun veya `project_root` alanını depo köküne göre ayarlayın.
Retrospektif sağlayıcı için şu iki alanı ekleyin:

```json
{
  "identity_policy": "retrospective_sha_standardization",
  "sha_reference_dir": "../devrescue-data-share/sha-reference-v1"
}
```

`sha_reference_dir` mutlak olabilir. Göreli değer `project_root` üzerinden
çözülür. `raw_data_path` kaynak manifestindeki birincil dosyayı göstermelidir.
Politika belirtilmezse retrospektif politika kullanılır. SHA referansı eksikse
sağlayıcı `MISSING_DATA` döndürür. Strict çalışma için
`identity_policy: "strict_historical"` açıkça seçilir. Bu modda doğrulanmış
zamansal commit–hesap kanıtı olmadığı için teknik katkılar çözülemeyen girdi
olarak raporlanır.

## As-of ve ML tüketimi

```python
from devrescue.config import load_config
from devrescue.data.asof import get_events_asof
from devrescue.data.event_provider import get_target_comments, prepare_ml_event_inputs
from devrescue.data.raw_io import load_events
from devrescue.ml.splits import canonical_split_periods

archive = load_events(load_config("config/local.json"))
period = canonical_split_periods()[0]
history = get_events_asof(archive, period.cutoff)
targets = get_target_comments(archive, period.cutoff, period.label_end)
prepared = prepare_ml_event_inputs(archive, period)
```

`prepared.context` H, R12, F6 ve geçmiş sosyal çiftleri içerir.
`prepared.target_comments` yalnız `[cutoff, label_end)` içindeki gözlenmiş temiz
yorumlardır. Sabit H(C) sözlüğü iki tarafta da aynı adlandırmayı sağlar.
Aktivite, aday ve özellik kapsamı ilgili kesimin olaylarından türetilir.
Sabit SHA referansı retrospektif standardizasyondur. Tarihsel kullanılabilirlik
kanıtı üretmez.

RxJava yorum kapsamının bitişi doğrulanmadığı için `observed_until=null` ve
`label_horizon_status=INCOMPLETE_HORIZON` taşınır. Kalite uyarısı
`rxjava_pr_comment_coverage_unverified` olarak kalır. Bu yüzey
`PreparedSplit` veya negatif etiket üretmez. Mevcut ML sözleşmesi tamamlanmış
hedef dönemi için doğrulanmış UTC bitiş zamanı ister.

### 18 Aralık 2026 — Geçmiş ML tüketimi

PR #22 ve #26 sonrasında şema, zaman, pencere ve grafik denetimlerinden
geçen `partial` F6 girdilerinden aday ve özellik üretilebilir. Geçmiş sosyal
çiftler H görünümünden alınır. Aşağıdaki örnek yukarıdaki `prepared` nesnesini
kullanır ve hedef yorumlarına erişmez.

```python
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.features import compute_pair_features

ctx = prepared.context
pairs = generate_candidates(ctx.ml_snapshot, ctx.history_social_pairs)
features = [compute_pair_features(ctx.ml_snapshot, pair) for pair in pairs]
```

`b830e4c` üzerindeki [birleşik doğrulamada](person1-acceptance.md) dört dönem
ve C için toplam 6.198 aday ve 37.188 özellik değeri elde edildi. Tam SHA
sürümü ve referans manifestinin SHA256 değeri [ortak sözleşmeyle](contracts.md)
uyumludur. Kapsam uyarıları `ctx.metadata.warnings` ve teknik eksikler
`ctx.quality["technical"]` ile birlikte yorumlanmalıdır.
`build_temporal_dataset` hâlen `ModuleNotReady` üretir. Doğrulanmamış hedef
kapsamı gerçek eğitimi engeller. Son PR tarihi proxy olarak kullanılmaz.
[Yöntem belgesi](person1-data-methodology.md) iki zaman sınırını açıklar.

## PR #24 sonrası teknik doğrulama

Depo kökünde aşağıdaki PowerShell örneğini çalıştırın. Referans yolu kendi
bilgisayarınızdaki dizini göstermelidir. Örnek mevcut yapılandırma dosyasını
yerinde değiştirmeden kullanır.

```powershell
$env:DEVRESCUE_SHA_REFERENCE_DIR = 'C:\path\to\sha-reference-v1'
@'
from dataclasses import replace
from os import environ

from devrescue.config import load_config
from devrescue.context import build_analysis_context_from_asof
from devrescue.data.asof import get_events_asof
from devrescue.data.raw_io import load_events
from devrescue.ml.splits import canonical_split_periods

config = load_config("config/default.json")
config = replace(config, values=config.values | {
    "sha_reference_dir": environ["DEVRESCUE_SHA_REFERENCE_DIR"],
    "identity_policy": "retrospective_sha_standardization",
})
archive = load_events(config)
cutoffs = [period.cutoff for period in canonical_split_periods()] + [config.cutoff]
for cutoff in cutoffs:
    events = get_events_asof(archive, cutoff)
    context = build_analysis_context_from_asof(events, cutoff, {})
    print(cutoff, len(events.contributions), events.quality["technical"])
    for snapshot in (context.historical_snapshot, context.technical_active_snapshot,
                     context.ml_snapshot):
        print(snapshot.metadata.purpose, len(snapshot.technical_developers),
              len(snapshot.modules), len(snapshot.technical_edges))
'@ | py -3.13 -m uv run --locked python -
```

PR #24'ün birleştiği `572c9d4` sürümünde C kesiminde 2.267 kapsam commit'i,
2.029 katkı üreten commit, 238 kapsamda katkısız commit ve 3.464 tekil
SHA–modül katkısı beklenir. H, R12 ve F6 için teknik geliştirici/modül/kenar
üçlüleri sırasıyla 72/56/340, 27/40/144 ve 14/15/53'tür. Teknik kapsam
paydasına, geçerli bir modüle bağlanan en az bir dosya olayı bulunan
commit'ler girer. Yol ve rename çözümlemesi değiştiğinde payda da değişebilir.
`module_missing_identity` modül başına benzersiz commit sayısını verir.
Aynı commit birden çok modülde sayılabilir.

## Eski giriş paketi ve kalite raporu sürümü

PR #23'te teslim edilen paketin ve ZIP'in hash'leri sabittir. Paket
bütünlüğünü bağımsız manifest sabitlemesiyle doğrulamak için:

```powershell
py -3.13 -m uv run --locked python -m devrescue.data.technical_input verify `
  '<yerel paket dizini>' `
  --expected-manifest-sha256 9f8c90c4518b3786998e3e178de9b4d551887ea68ee85f7f8306d71d2c5354ba
```

Bu komutun gösterdiği katkı sayısı, komutu çalıştıran checkout'taki teknik
tüketiciyle yeniden hesaplanır. Kimlik ve dosya kayıtları doğrulanmış
kaynaklarla aynı kalır. `--reference-dir` ile yapılan tam doğrulama ayrıca
türetilmiş kalite raporunu karşılaştırır. PR #24 sonrasında eski paket için
`Package quality report differs from verified results: technical.` hatası
beklenir. Eski raporu yeniden doğrulamak için
`aedd7c57ed7a39291db4fd5aeb956b2bfd0bee0e` kodunu ayrı bir ortamda çalıştırın
ve iki doğrulama seçeneğini birlikte verin. Mevcut paket ve ZIP korunur.

Yeni türetilmiş teslimlerde raporu yeni bir çıktı olarak sürümlemek gerekir.
Raporun manifestine teknik tüketicinin tam Git commit'i ve kullanılan modül
kurallarının SHA256 değeri eklenmesi önerilir. Çalışma ağacında tüketiciye
etki eden değişiklik varsa kaynak dosya hash'leri de kaydedilmelidir.
Kimlik referansı, kaynak arşiv ve teknik tüketici sürümü ayrı alanlardır.

## Paket içi alanlar

`CleanEventBundle.raw_comments` yorum satırlarını arşiv sırasıyla korur.
`identity_map` teknik kimlik satırlarını, `raw_commit_files` normalize dosya
olaylarını taşır. `quality["_social_inputs"]` sağlayıcıya özel PR sahibi ve
yorumcu gözlemlerini, kaynak konumlarını ve sabit hesap eşlemesini saklar.
Ortak tüketiciler bu dahili alanı okumamalıdır.

`quality["archive"]` arşiv toplamlarını ve kaynak karantinasını taşıyan tanısal
alandır. As-of çıktısında kesim kalitesi `quality["cutoff"]`, teknik kalite
`quality["technical"]` ve arşiv satır mutabakatı
`quality["archive_comment_reconciliation"]` altında tutulur. Bu sayımlar
ML özelliği veya aday kaynağı olarak kullanılmaz. Kaynak manifestinin hash’i
`Metadata.source_manifest_hash` alanındadır. Ayrı SHA referans hash’i ile
diğer kimlik provenansı `quality["identity_provenance"]` altında kalır.

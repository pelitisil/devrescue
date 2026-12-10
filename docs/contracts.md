# Ortak yüzey ve bağımlılık sözleşmesi

PRD 1.3 / schema_version 3. `contracts/types.py` G0 başlangıç taslağıdır;
Beyza tip alanlarını, Ömer imzaları ekiple dondurur. Algoritma stubları
`ModuleNotReady` üretir; boş listeyle başarı taklidi yapmaz.

| Sahip | Dosya ve yüzey |
|---|---|
| 1 | `data/raw_io.py`: `load_events(config)` |
| 1 | `data/asof.py`: `get_events_asof(clean_events, cutoff)` |
| 2 | `data/technical.py`: `resolve_technical_events(raw_commit_files, identity_snapshot, cutoff, module_rules)` |
| 2 | `graphs/builders.py`: `build_snapshot(asof_events, start, end, purpose)` |
| 2 | `graphs/similarity.py`: `cosine_similarity(vector_a, vector_b)` |
| 3 | `ml/dataset.py`: `build_temporal_dataset(clean_events, split_spec)` |
| 3 | `ml/training.py`: `train_and_evaluate(dataset, config)` |
| 3 | `ml/scoring.py`: `score_pairs(context, pairs, model)` |
| 4 | `analysis/metrics.py`: `compute_metrics(snapshot)` |
| 4 | `visuals/networks.py`: `render_networks(snapshot, metrics, output_dir)` |
| 4 | `risk/removal.py`: `simulate_removal(context, developer_id)` |
| 5 | `recommendations/engine.py`: `recommend(context, removal, score_provider, limit=3)` |
| 5 | `context.py`: `build_analysis_context(clean_events, cutoff, model_info)` |
| 5 | `orchestration.py`: `assemble_analysis(config)` |

## Veri akışı

1. Kişi 1 ham dosyayı okur, kimlik/sosyal olayları çıkarır.
2. `get_events_asof` içinde Kişi 2'nin **saf** teknik dönüşümü çağrılır.
   Teknik yardımcı `data.asof`/`data.raw_io` geri çağrısı yapmaz.
3. Kişi 2'nin grafik kurucusu H, R12 ve F6 görünümlerini üretir.
4. Kişi 3 kendi kesimlerinde bu yüzeyleri kullanır; kimlik veya grafik tekrar yazmaz.
5. Kişi 4 metrik/görsel/RemovalResult üretir.
6. Kişi 5 bağlamı, öneri motorunu ve UI'yı birleştirir.

Tüm tarihler UTC, aralıklar `[start,end)`'dir. H arşiv başlangıcından C'ye;
R12 son 12 takvim ayına; F6 son 6 takvim ayına bakar.
Sosyal varsayılan kişi ve sosyal node removal H üzerinde çalışır.
Risk modülleri **R azalan** sıralıdır; yalnız eşit R'de alternatif sayısı devreye girer.
Mevcut tarihsel sosyal bağda RF çağrılmaz; eski bağ son altı ay sessiz diye yok sayılmaz.
Öneri skoru d silinmeden hesaplanır; 0–3 benzersiz aday/modül döner.

Veri gerçek SNet şeması incelenmeden ham alan adları varsayılamaz. Metadata
özetleri, model sürümü ve dönemler sonuçlarla taşınır. `evaluation` geçmiş test
kesimindedir; UI'daki C ile eşit olmak zorunda değildir.

## Kimlik politikası ve SHA provenans sözleşmesi (2026-12-09)

- **Ortak geliştirici anahtarı (`developer_id`):** Tüm grafik, ML, analiz, risk ve öneri
  yüzeylerinde kanonik anahtar `dev:<login>` (küçük harf) olarak korunur (`schema_version=3`).
  Sayısal GitHub hesap kimliği (`github_user_id`), sosyal okuyucuda (`created_by.id`,
  `comments[].author.id`) ve SHA referansında kaynak konumuyla taşınır; aynı `github_user_id`'ye
  sahip kayıtlar (kullanıcı adı değişmiş olsa bile) tek bir kanonik `dev:<login>` altında birleştirilir.
- **Birebir SHA eşlemesi ve karantina:** Teknik commit eşlemesi yalnızca sabit SHA v1 referansı
  üzerinden birebir `commit_sha` ile yapılır. Aynı ad/e-posta başka commit'lere yayılmaz.
  Eşleşmeyen ve çakışan kayıtlar karantinada ve `quality` raporunda neden koduyla kalır;
  sosyal ağ düğümleri teknik eşleme eksikliği nedeniyle silinmez.
- **Politika ayrımı (yapay tarih yok):**
  - `strict_historical`: Yalnızca kesim öncesi gözlenen tarihsel kanıtlar (olaylar, aktivite ve rename sınırları).
  - `retrospective_sha_standardization`: Gözlem tarihinde sabitlenen SHA v1 referansıyla geriye dönük kimlik standardizasyonu; yapay `available_at` üretilmez.
- **Aşağı akışa taşınan provenans alanları (`quality` / `model_card` / UI):**
  `identity_policy`, `sha_reference_version`, `sha_reference_manifest_hash`, `observed_until`
  ve modül/dönem bazlı eşleşmeyen katkı kapsam uyarıları ML değerlendirme ve arayüz katmanlarına
  eksiksiz aktarılır. RF modeli, 6 özellik ve 6 aylık dönemler değişmez.

### 1. Kanonik `dev:<login>` seçim kuralı (aynı `github_user_id` için)

Aynı sayısal `github_user_id` altında birden fazla login gözlendiğinde (ör. 2015 sosyal arşivi
ile bugünkü SHA referansında kullanıcı adı değişikliği):

1. Sosyal tarihsel arşivde (`H(C)`) o `github_user_id` için gözlenen **en güncel** `login`
   (zaman eşitliğinde alfabetik olarak en küçük, küçük harfli) kanonik `dev:<login>` seçilir.
   Böylece mevcut sosyal ağ düğümleri (`167` düğüm) bozulmaz.
2. Geliştirici sosyal arşivde hiç yer almıyorsa SHA referansındaki `github_login` (küçük harf)
   kanonik `dev:<login>` olarak kullanılır.
3. Aynı `github_user_id` altında çözülemeyen bir çakışma veya tutarsızlık varsa kayıt
   `conflict` olarak karantinaya alınır; tahminen birleştirilmez.

### 2. Teknik sağlayıcı (`resolve_technical_events`) için kimlik kayıt şeması ve örnekler

- `strict_historical` kayıtları mevcut `status == "verified"` ve `available_at < cutoff`
  kuralını korur.
- `retrospective_sha_standardization` kayıtlarında **yapay `available_at` üretilmez**
  (`available_at: null`). `technical.py` yalnızca `identity_policy == "retrospective_sha_standardization"`
  ve `status == "matched_retrospective"` durumunda `available_at is None` olmasına izin verir;
  `unmatched` ve `conflict` kayıtları unresolved/karantina olarak raporlanır.
- Teknik tarafta `raw_author_key` birebir `"commit:<sha>"` biçimindedir.

**Örnek 1 — `matched_retrospective` (eşleşti):**
```json
{
  "raw_author_key": "commit:0c26c9c416f4bb7dbbf4d426d29ec50ebb95187a",
  "developer_id": "dev:artem-zinnatullin",
  "github_user_id": 967132,
  "status": "matched_retrospective",
  "reason_code": "github_author_account_present",
  "identity_policy": "retrospective_sha_standardization",
  "evidence_type": "github_commit_sha_reference",
  "evidence_id": "sha_ref:v1:0c26c9c416f4bb7dbbf4d426d29ec50ebb95187a",
  "available_at": null,
  "observed_on": "2026-12-06",
  "sha_reference_version": "v1",
  "sha_reference_manifest_hash": "<64-hex-sha256>"
}
```

**Örnek 2 — `unmatched` (eşleşmedi / karantina):**
```json
{
  "raw_author_key": "commit:1111111111111111111111111111111111111111",
  "developer_id": null,
  "github_user_id": null,
  "status": "unmatched",
  "reason_code": "github_author_account_null",
  "identity_policy": "retrospective_sha_standardization",
  "evidence_type": "github_commit_sha_reference",
  "evidence_id": "sha_ref:v1:1111111111111111111111111111111111111111",
  "available_at": null,
  "observed_on": "2026-12-06",
  "sha_reference_version": "v1",
  "sha_reference_manifest_hash": "<64-hex-sha256>"
}
```

**Örnek 3 — `conflict` (çakışma / karantina):**
```json
{
  "raw_author_key": "commit:2222222222222222222222222222222222222222",
  "developer_id": null,
  "github_user_id": 123456,
  "status": "conflict",
  "reason_code": "identity_conflict",
  "identity_policy": "retrospective_sha_standardization",
  "evidence_type": "github_commit_sha_reference",
  "evidence_id": "sha_ref:v1:2222222222222222222222222222222222222222",
  "available_at": null,
  "observed_on": "2026-12-06",
  "sha_reference_version": "v1",
  "sha_reference_manifest_hash": "<64-hex-sha256>"
}
```

### 3. Provenans alanlarının kesin paket konumu (`schema_version=3` korunur)

`contracts/types.py` içindeki `Metadata` alanları kırılmadan, provenans bilgileri tüm
paketlerde (`CleanEventBundle`, `AsOfEventBundle`, `TechnicalEventBundle`, `AnalysisContext`,
`AnalysisBundle`) **`quality["identity_provenance"]`** altında, ML tarafında ise ayrıca
**`ModelBundle.model_card["identity_provenance"]`** altında şu şemayla taşınır:

```json
{
  "identity_policy": "retrospective_sha_standardization",
  "sha_reference_version": "v1",
  "sha_reference_manifest_hash": "<64-hex-sha256>",
  "observed_until": "2015-08-05T23:59:59Z",
  "sha_observed_on": "2026-12-06"
}
```

# Başlangıç paketi doğrulaması

1 Aralık 2026 — Linux, Python 3.12.14.

- `uv run --locked pytest -q`: 7 başlangıç testi geçti.
- `uv run --locked ruff check .`: başarılı.
- `uv lock --check`: başarılı.
- `uv build`: kaynak dağıtımı ve wheel üretildi.
- Testler: proje dışından import, yapılandırma yolları, geçersiz kuralların reddi, eksik veri/uygulanmamış analiz davranışı ve Streamlit başlangıç ekranı.
- ZIP dosyaları kaynak dosyalarla byte düzeyinde karşılaştırıldı; arşiv bütünlüğü kontrol edildi.

Gerçek veri temizleme, ağ analizi, model eğitimi ve öneri algoritmaları henüz uygulanmadı; bunların doğrulandığı iddia edilmez. Windows kurulum komutları README içinde sunulur; Windows ortamında çalıştırılmadı.

## 18 Aralık 2026 — Kişi 1 doğrulama kaydı

Yukarıdaki sonuçlar 1 Aralık başlangıç paketine aittir. Birleşik kodun
önceki Windows koşusunda `b830e4c` için **900 passed, 8 skipped** kaydedildi.
Atlanan sekiz gerçek symlink senaryosu Windows ayrıcalık sınırına bağlıydı.
Junction testleri geçti. [Kabul kanıtları](person1-acceptance.md) gerçek
veri kesimlerini ve sentetik testleri ayırır. Temiz kurulum ve yeni fiziksel
paket denetimi V5-B kapsamında bekliyor.

## 23 Aralık 2026 — Kişi 1 V5-B · Windows

**Doğrulanan taban** `7a3461f9809f560edd175c5a7efca4771a3107b5`,
`feature/person-1-v5-final-delivery` ile `origin/develop` aynı commit'te.
İlk kontrol sırasında sağlayıcı dalı `51d361a`, develop `f3df0f4` idi.
PR #25 ve #28'in birleşmesinden sonra değişen iki dosya
`src/devrescue/graphs/builders.py` ve `tests/graphs/test_builders.py` oldu.
Bu nedenle son üretimler, bütün testler ve kesim hesapları yeni tabanda
ayrıca kontrol edildi. Belge değişiklikleri fiziksel üretimlerden sonra geldi.

### Ortam ve komutlar

18 Aralık'ta boş ve Git dışında tutulan `artifacts/person1-v5-env` dizininde
kurulan ortam korundu. 23 Aralık'ta kurulu sürümler, kilit, import konumları
ve paket tutarlılığı yeniden kontrol edildi. Mevcut `.venv` kullanılmadı.
Aşağıdaki kurulum komutları depo kökünden, yalnız yeni ortam için uygulanır.
Çevrimdışı kurulum önbellekteki Python 3.12 ve kilitli paketleri gerektirir.

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location) 'artifacts\person1-v5-env'
if (Test-Path -LiteralPath $env:UV_PROJECT_ENVIRONMENT) { throw 'Yeni bir ortam yolu seçin.' }
uv sync --locked --offline --extra dev --python 3.12 --link-mode copy
$python = '.\artifacts\person1-v5-env\Scripts\python.exe'
& $python -I -B -m ensurepip --default-pip
```

Ortam zaten varsa doğrudan aşağıdaki kontroller kullanılır.

```powershell
$python = '.\artifacts\person1-v5-env\Scripts\python.exe'
& $python -I -B -m pip --version
& $python -I -B -m pip check
& $python -I -B -c "import sys,contracts,devrescue,pytest; print(sys.version,sys.prefix,contracts.__file__,devrescue.__file__,pytest.__file__)"
& $python -X utf8 -I -B -m devrescue.pipeline --config config/default.json --check
& $python -I -B -m pytest -p no:cacheprovider -q -rs --tb=short
& $python -I -B -m ruff check --no-cache .
& $python -I -B -m ruff format --check --no-cache --output-format concise .
$files = @(git diff --name-only --diff-filter=ACMR f3df0f4...51d361a -- "*.py")
& $python -I -B -m ruff format --check --no-cache $files
& $python -I -B -m ruff format --check --no-cache src/devrescue/graphs/builders.py tests/graphs/test_builders.py
git diff --check 51d361a 7a3461f
git diff --check
```

- CPython 3.12.16 (Windows AMD64), uv 0.13.11, pip 26.3, devrescue 0.1.0,
  pytest 9.2.0, Ruff 0.17.6, NumPy 2.5.5, pandas 2.3.3, NetworkX 3.7,
  SciPy 1.18.1, scikit-learn 1.9.1, joblib 1.6.0, Matplotlib 3.11.2 ve
  Streamlit 1.67.0. Ortamda kilitteki sürümlerle eşleşen 54 dağıtım ve
  `ensurepip` ile sağlanan pip bulundu. `pip check` bağımlılık hatası bulmadı.
- `sys.prefix` ve pytest yeni ortamı gösterdi. Proje düzenlenebilir
  kurulduğundan `devrescue` depo içindeki `src/devrescue`, `contracts`
  depo kökündeki `contracts` üzerinden yüklendi. İzole importta paketler
  eski ortamdan alınmadı. `pipeline --check`, `scaffold_check_ok` döndürdü.
  Bu komut yalnız kurulum ve yapılandırmayı denetler.
- `uv.lock` SHA256 `6ceca370314624882e02a580d741008d7a0f3c2a0fcd358566643a5567832ba1`.
  Tam sürüm listesi yerel `artifacts/person1-v5-checks/environment.json`
  dosyasında. SHA256 `410bfdce44945a67976d78228362c0755f6a664c75ddceec70c0094fee962d64`.

### Testler ve platform sınırları

| Koşu | Geçti | Atlandı | Başarısız | Açıklama |
| --- | ---: | ---: | ---: | --- |
| Önceki `b830e4c` | 900 | 8 | 0 | 18 Aralık kaydındaki karşılaştırma noktası |
| `51d361a` ile başlayan koşu | 900 | 8 | 0 | 222,95 sn. Çalışma sırasında dal değiştiği için son kabulde aşağıdaki sabit taban esas alındı. |
| `7a3461f` tam pytest | 921 | 8 | 0 | 180,19 sn. PR #28'in yedi geçersiz sürüm ve üç görünüm kombinasyonu 21 ek test sağladı. |
| `7a3461f` KAB06 hedefli | 3 | 0 | 0 | 39,22 sn. Tam koşunun alt kümesi. [Ek inceleme](person1-kab06-review.md) ayrıca yapıldı. |

[Gerçek symlink testleri](../tests/data/test_event_exports.py#L325)
hesabın bağlantı oluşturma ayrıcalığı olmadığı için atlandı. Sekiz durum
yorum CSV'si, manifest, iç dizin, alt dizindeki katkı CSV'si, kırık bağlantı,
döngü, zincir ve paket içine bağlantıdır. Dış dizin, iç döngü, kırık hedef
ve kök dizin için [dört NTFS junction testi](../tests/data/test_event_exports.py#L371)
geçti. Güvenlik ayarları değiştirilmedi. Bu koşu Windows ile sınırlı.

Ruff lint geçti. Depo genelinde format kontrolü çıkış kodu **1** verdi.
35 dosyada fark var, 94 dosya uygun. Sağlayıcı dalının 10 Python dosyası
ve grafik düzeltmesinin iki dosyası ayrı ayrı geçti. Otomatik biçimlendirme
uygulanmadı. `git diff --check` temiz. INT-01'in grafik girişindeki tür
denetimi düzeldi. Diğer katmanların koordinasyonu, INT-03 Linux denetimi
ve INT-04 format borcu açık.

### Girdi ve koruma kanıtı

[Kaynak manifesti](source_manifest.json) üzerinden boyut ve SHA256 kontrolü
yapıldı. ZIP'in 169.881.076 baytlık içeriğinin MD5'i
`1a03c3add64b87e293cffe504ffa857e` ile kayıtlı Zenodo metadata değerine
uydu. İki ZIP üyesi çıkarılmış dosyalarla bayt düzeyinde aynı. Önceki
HTTP 429 sınırlılığı geçerli. Yeni yayıncı veya GitHub veri sorgusu yapılmadı.

| Girdi | Doğrulanan SHA256 |
| --- | --- |
| `docs/source_manifest.json` | `b3fc6dd493337fe01d1bb49926c946ea7d16bba1786dea7020114423868d054f` |
| `dataset.zip` | `2c5c434d25a13f2e3944460c56ef2f6f92c95c8cb717396a6707ceadfc172d65` |
| `ReactiveX-RxJava.json` | `26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c` |
| `truck_factors.json` | `03ab8bd83e57372fe80a791f01d29f657e0a26d4ac76dca3c8d0932fb87c4b8b` |
| `rxjava-sha-account-2026-12-06-v1` manifesti | `7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852` |
| PR #23 teknik giriş manifesti | `9f8c90c4518b3786998e3e178de9b4d551887ea68ee85f7f8306d71d2c5354ba` |
| PR #23 ZIP | `19fae44a610c7720e9ceafaf4f3135c4a916c542941bf24498516ee90536a291` |
| `config/identity/rules.json` | `f0180a6b765ea3aa5ed52dfb3197e7c1e464f2325f1c15cb223eadfa10c4c5ba` |
| `config/modules/rules.json` | `8ec685ed41cf682effea781358084e6bb0c096ffb10e8e4e0da8a6e468da6ae1` |
| `config/bots.json` | `0fa10d05c6624c3ef751388de8dfd8e0aba9a3ac64742f75f99d1da6d62f7c9a` |
| V4 ve tekrarının manifesti | `50e8020d33699b6522dc9b5786fcf60d91aadaa04d92322cdb3d7275eabf759a` |
| Düzeltilmiş V4 ve tekrarının manifesti | `d778dab9f6f1f7e555e81969032c48b8941fd50ac9ad5412e534a4988a7337b2` |

Sabit referansın JSON ve CSV dosyaları 3.015 SHA için birlikte denetlendi.
PR #23 bağımsız manifest özetiyle açıldı. ZIP bütünlük kontrolü ve altı
dosyanın ad ve bayt eşitliği geçti. Bu paketin kalite raporu eski tüketiciye
aittir. Dört V4 dizini kendi özetleriyle `verify_delivery` denetiminden geçti.

`artifacts/person1-v5-checks/inputs-before.json` ve `inputs-after.json`
arşivi, paylaşım dizinini, önceki V4 dosyalarını, sabit yapılandırmaları ve
bağımlılık dosyalarını kapsıyor. **80/80** yol, boyut ve SHA256 aynı.
İki envanterin SHA256 değeri
`ed24912d966a552a4717ef734d80bf506f48a81b21137dd59ea001731868243c`.

### Üretim ve bağımsız kontrol

Aşağıdaki iki çıktı yolu ilk üretimde yoktu. Tekrar çalıştırmak için yeni
ve kullanılmamış yollar seçin. Tam manifest eşitliği için aynı commit,
aynı kaynak dosya baytları ve temiz üretici ağacı gerekir.

```powershell
$python = '.\artifacts\person1-v5-env\Scripts\python.exe'
& $python -I -B -m devrescue.data.event_exports --config config/default.json --sha-reference-dir ../devrescue-data-share/sha-reference-v1 --output-dir artifacts/person1-v5-7a3461f
& $python -I -B -m devrescue.data.event_exports --config config/default.json --sha-reference-dir ../devrescue-data-share/sha-reference-v1 --output-dir artifacts/person1-v5-7a3461f-repeat
```

İki üreticinin döndürdüğü değerler paket dışındaki
`artifacts/person1-v5-checks/person1-v5-7a3461f.sha256` ve
`person1-v5-7a3461f-repeat.sha256` dosyalarına ayrı kaydedildi.
Aşağıdaki denetim mevcut kopyaları salt okunur açar. Beklenen özet doğrudan
bu kayıttan alınır. Üretimle aynı makinedeki iki kopya bağımsız imza sağlamaz.

```powershell
$python = '.\artifacts\person1-v5-env\Scripts\python.exe'
$pin = 'a5ab535eb5a9900ebae1dda39a249822139d4ad742f203737eddcfeca2364db2'
foreach ($dir in 'artifacts/person1-v5-7a3461f','artifacts/person1-v5-7a3461f-repeat') {
    & $python -I -B -c "from pathlib import Path; import sys; from devrescue.data.event_exports import verify_delivery; verify_delivery(Path(sys.argv[1]),sys.argv[2])" $dir $pin
    if ($LASTEXITCODE -ne 0) { throw "Paket doğrulanamadı $dir" }
}
```

Her iki manifestin 26 üretici kaynağı ve üç kural özeti diskten tekrar
hesaplandı. Teknik ve grafik kaynaklarının son Git değişikliği
`1746e01cc87fab6866b88ed206c00714818b95c7` ile
`technical_consumer_commit` eşleşti. [Kabul kaydı §8–9](person1-acceptance.md)
iki eşit 12 dosyalı envanteri ve beş kesimi içerir. Yerel `outputs.json` ve
`windows-7a3461f.json` denetim özetleridir. Önceki kesim özetiyle sonuncusu
bayt düzeyinde aynı. 6.198 aday ve 37.188 geçmiş özellik değeri doğrulandı.
Bu kapsam gerçek RF eğitimi, tüm ürün kurulumu veya G3/G4 kabulü sağlamaz.

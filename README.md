# DevRescue

BLM4150 Sosyal Ağ Analizi projesi • **PRD 1.3** • Python **3.12** • veri sözleşmesi **3**.

ReactiveX/RxJava deposundaki Pull Request (PR) yorum etkileşimlerinden oluşan
yönlü/ağırlıklı **sosyal ağ (`H`)**, son 12 aylık modül katkılarından oluşan iki
parçalı **aktif teknik ağ (`R12`)** ve son 6 aylık **ML özellik penceresi (`F6`)**
birlikte modellenerek düğüm çıkarma (node removal) simülasyonu, Random Forest
bağlantı tahmini ve en fazla 3 açıklanabilir önleyici iş birliği önerisi üretilir.

## İlk kurulum — Windows PowerShell

ZIP'i açın ve **pyproject.toml dosyasının bulunduğu devrescue klasörünü**
PyCharm/VS Code ile açın. Terminal de aynı klasörde olsun. Python 3.12 gerekir.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m devrescue.pipeline --config config/default.json --check
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Sanal ortamı aktive etmek zorunlu değildir; bu komutlar PowerShell execution
policy değişikliği istemez. IDE yorumlayıcısı `.venv/Scripts/python.exe` olmalı.
Gerçek veri veya model dosyası eksikse uygulama **asla sessizce sentetik veriye
geçmez**; sol menüdeki *Sentetik Fixture Önizleme Modu* yalnızca kullanıcı açıkça
seçtiğinde etiketli olarak çalışır.

## Alternatif — uv ile kilitli ortam

Bilgisayarda uv ve Python 3.12 varsa:

```sh
uv sync --locked --extra dev
uv run --locked python -m devrescue.pipeline --config config/default.json --check
uv run --locked pytest
uv run --locked streamlit run app.py
```

Linux/macOS pip yolu: `python3.12 -m venv .venv`, ardından yukarıdaki Windows
komutlarında yorumlayıcı yerine `.venv/bin/python` kullanın.
`uv.lock` ortamın ana kilididir. `requirements.txt` ve `requirements-dev.txt`
ondan türetilmiştir; üçünü birbirinden bağımsız düzenlemeyin.

## Kimin bölümü nerede

| Kişi | Sorumlu | Dosyalar |
|---|---|---|
| 1 | Beyza Ayan | `data/raw_io.py`, `identity.py`, `social.py`, `asof.py`, `config/identity`, ortak tip içeriği |
| 2 | Zeynep Işıl Pelit | Repo başlangıcı, `data/technical.py`, `graphs/`, `config/modules` |
| 3 | Nisanur Gören | `ml/`, `config/ml.json`, zamansal RF deneyi |
| 4 | Elif Nur Aydın | `analysis/`, `visuals/`, `risk/` |
| 5 | Ömer Faruk Bakırcı | `recommendations/`, `ui/`, `app.py`, `context.py`, `orchestration.py`, `pipeline.py` içeriği |

Kişi 2 klasör/dosya iskeletini açar; bu bütün dosyaların algoritmasını yazmak
anlamına gelmez. `contracts/types.py` paketlenebilir bir G0 **taslağıdır**;
Beyza ve ekip G0'da alanları onaylayıp dondurmalıdır.

## Proje dizinleri

- `src/devrescue/`: alan kodları ve başlangıç komutları.
- `contracts/`: kökteki ortak tip paketi; editable/wheel kurulumuna dahil.
- `config/`: sürümlü parametreler ve henüz doğrulanmamış eşleme kural taslakları.
- `tests/fixtures/`: açıkça sentetik örnekler ve elle hesaplanmış beklentiler.
- `tests/scaffold/`: yalnız başlangıç altyapısının kontrolleri.
- `tests/data`, `graphs`, `ml`, `analysis`, `visuals`, `risk`, `recommendations`,
  `ui`, `integration`: ilgili kişinin ekleyeceği gerçek kabul testleri.
- `data/raw`, `interim`, `processed`: gerçek veri Git'e eklenmez.
- `artifacts/`: model/görsel/rapor çıktıları Git'e eklenmez.
- `docs/prd/`: Google Docs'tan alınmış 1.3 metin kopyaları; kaynak bağlantıları içinde.
- `.github/`: issue/PR şablonları ve GitHub kullanıcı adı gerektiren CODEOWNERS örneği.

## Ekipte ilk gün

1. Kişi 2 repo başlangıcını yükler; dört arkadaşını collaborator olarak ekler.
2. Herkes `develop` dalında çalışır ve değişikliklerini `develop` dalına push eder. Daha büyük işler için `develop` tabanlı `feature/person-N-konu` dalı açıp PR hedefini `develop` seçebilirsiniz.
3. Beyza ortak tipleri ve ham alan sözlüğünü; sen teknik modül kurallarını;
   Nisanur split/etiket planını; Elif örnek metrik/görsel/riski; Ömer örnek
   öneri ve ekran akışını hazırlar.
4. Diğer kişinin kodunu beklerken `tests/fixtures` ile ilerleyin. Fixture gerçek
   veri veya gerçek ML başarısı yerine geçmez.
5. Küçük PR'larla birleşin. Genel çalışma: [CONTRIBUTING.md](CONTRIBUTING.md).

## Gerçek veri, SHA referansı ve eğitimli RF modeliyle çalıştırma

1. **Ham RxJava verisi:** [Veri yönergesi](data/raw/README.md) doğrultusunda
   yalnız hazır `ReactiveX-RxJava.json` dosyasını `data/raw/ReactiveX-RxJava.json`
   konumuna yerleştirin.
2. **Sabit SHA kimlik referansı:** `rxjava-sha-account-2026-12-06-v1` paketini
   `../devrescue-data-share/sha-reference-v1` konumuna yerleştirin (veya config
   içinde `sha_reference_dir` ile belirtin).
3. **Eğitilmiş RF modeli (yeniden eğitim gerekmez):** Teslim edilen 4 yan yana
   dosyayı (`evaluation_model.joblib`, `model_card.json`, `evaluation.json`,
   `feature_columns.json`) `artifacts/ml/` klasörüne yerleştirin. Model kartındaki
   sürüm uyumu için `scikit-learn==1.9.1` kullanılmalıdır.
4. **Çalıştırma:**
   - Kurulum kontrolü: `python -m devrescue.pipeline --config config/default.json --check`
   - Uçtan uca CLI pipeline: `python -m devrescue.pipeline --config config/default.json`
   - Streamlit uygulaması (6 sekme + hazır `render_networks` PNG görselleri + CSV/JSON indirme):
     `python -m streamlit run app.py`

Sosyal analiz **H**, teknik risk **R12**, ML girdileri **F6** görünümüdür;
üçü aynı kesime (`C = 2015-08-06T00:00:00Z`) bağlı olsa da dönemleri aynı değildir.
Kilitli RF test sonucu (`2015-01-01 → 2015-07-01`, eşik `0.2`): `Precision=0.0270`,
`Recall=0.3000`, `F1=0.0496` (`observed_until=null`, varsayımsal proxy sınırı
`2015-08-04T23:04:06Z` sınırlılığı ile). Formüller ve sözleşmeler:
[docs/contracts.md](docs/contracts.md) ve [docs/decisions.md](docs/decisions.md).

## 2B ve 3B ağ önizlemesi

İki doğrulanmış ağ HTML dosyanız hazırsa
[önizleme şablonunu](src/devrescue/visuals/network_preview.html) tarayıcıda
açıp `social_network.html` ve `technical_network.html` dosyalarını seçin.
**Ağları HTML olarak kaydet** ile her iki ağı içeren tek bir yerel dosya üretin.

Ham RxJava verisi ve SHA referansı hazırsa proje kökünde aşağıdaki komutlarla
PyVis kurmadan birleşik HTML üretilebilir. SHA referansı yapılandırmadaki
`sha_reference_dir` üzerinden okunur. Bu ayar yoksa önceki ortak dizin
`../devrescue-data-share/sha-reference-v1` kullanılır.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m devrescue.visuals.interactive --config config/default.json --preview
Invoke-Item .\artifacts\rxjava-interactive\DevRescue_RxJava_Aglari.html
```

Sosyal ağ tarihsel H(C) görünümüdür. Teknik ağ da varsayılan olarak H(C)
gösterir. Son 12 takvim ayının teknik katkılarını görmek için komuta
`--technical-period R12` ekleyin. Arayüz, seçilen teknik dönemi tarihleriyle
yazar. Ayrı `social_network.html` ve `technical_network.html` dosyalarının
üretimi için `pyvis==0.3.2` gerekir.

Sosyal ağda oklar yorum yapan geliştiriciden PR sahibine yönelir. Teknik ağın
ayrıntı paneli, seçili geliştirici veya modülün katkılarını gösterir. Tarayıcı
önizlemesi yerel ve çevrimdışı çalışır. Üretilen ağ dosyaları `artifacts/`
altında saklanır.

## GitHub'a ilk yükleme

[docs/github-baslangic.md](docs/github-baslangic.md) içindeki adımları uygulayın.
ZIP'te `.git` geçmişi ve kişisel GitHub kullanıcı adları bulunmaz. Otomatik
CI/dağıtım kurulmuş değildir. GitHub reposunda `main` için PR ve bir onay zorunluluğu, yönetici dahil bypass yasağı tanımlandı. `main` doğrudan push hedefi değildir; hazır sürüm `develop → main` PR ile aktarılır. Önceki PRD 1.0/1.1/1.2
paketleri yerine bu klasördeki **1.3** belgelerini kullanın.

## Kaynak ve kapsam

- [Proje raporu](https://docs.google.com/document/d/18LZqdbXTEM29T6VsJeZ4plWFUUA_8t2V/edit)
- [Güncel PRD klasörü](https://drive.google.com/drive/folders/1G88GVgjUDegt9u9-JfGQ9xQMJoTZYCxk)
- [SNet veri kaydı](https://zenodo.org/records/15223467), DOI 10.5281/zenodo.15223467.

Yeni API toplaması, scraping, NLP, GNN, başka depo veya model ailesi eklenmez.
Ekip kodu için lisansı henüz seçmedi; otomatik açık kaynak lisansı eklenmedi.
Veri lisansı, sizin kodunuzun lisansını otomatik belirlemez.

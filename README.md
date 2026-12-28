# DevRescue

BLM4150 Sosyal Ağ Analizi projesi • **PRD 1.3** • Python **3.12** • veri sözleşmesi **3**.

**Bu paket ekip başlangıç iskeletidir.** Kurulum denetimi ve Streamlit başlangıç
sayfası çalışır. Gerçek SNet verisi, kimlik/modül dönüşümü, grafik analizleri,
eğitimli RF, ayrılma hesabı ve öneri motoru henüz uygulanmamıştır.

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
Açılan başlangıç ekranında gerçek analiz sonucu beklemeyin.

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

## Gerçek veriye geçiş

[Veri yönergesi](data/raw/README.md) ile yalnız hazır RxJava JSON'u ekleyin.
`python -m devrescue.pipeline --config config/default.json` mevcut iskelette
bilerek tamamlanma hatası verir: veri yoksa çıkış 2, veri olsa bile algoritma
hazır değilse çıkış 3. `--check` başarısı, analiz veya modelin hazır olduğunu
**göstermez**. Pipeline'ı Kişi 5 gerçek alan fonksiyonlarına bağlayacak.

Sosyal analiz **H**, teknik risk **R12**, ML girdileri **F6** görünümüdür;
üçü aynı kesime bağlı olsa da dönemleri aynı değildir. Formüller ve sözleşmeler:
[docs/contracts.md](docs/contracts.md).

## 2B ve 3B ağ önizlemesi

İki doğrulanmış ağ HTML dosyanız hazırsa
[önizleme şablonunu](src/devrescue/visuals/network_preview.html) tarayıcıda
açıp `social_network.html` ve `technical_network.html` dosyalarını seçin.
**Ağları HTML olarak kaydet** ile her iki ağı içeren tek bir yerel dosya üretin.

Ham RxJava dosyaları `data/raw` altında ve sabit SHA referansı
`../devrescue-data-share/sha-reference-v1` altında hazırsa proje kökünde
aşağıdaki komutlarla birleşik HTML üretilebilir.

```powershell
.\.venv\Scripts\python.exe -m pip install pyvis==0.3.2
.\.venv\Scripts\python.exe -X utf8 -m devrescue.visuals.interactive --preview
Invoke-Item .\artifacts\rxjava-interactive\DevRescue_RxJava_Aglari.html
```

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

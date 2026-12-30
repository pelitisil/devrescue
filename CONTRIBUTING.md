# Ekip çalışma kuralları

## Günlük akış

```sh
git switch develop
git pull --ff-only
git pull --ff-only origin develop
```

Dal adı kendi kişi numaranıza göre değişir. Örnekler:
`feature/person-1-identity`, `feature/person-3-temporal-dataset`,
`feature/person-4-removal`, `feature/person-5-recommendations`.
Kişi 2'nin ilk dalı `feature/person-2-repo-setup` olabilir.

Kendi dosyanızı, ilgili testlerinizi ve yöntem notunuzu aynı küçük PR'da gönderin.
Günlük çalışma ve push hedefi `develop` dalıdır. `main` doğrudan push kabul etmez: PR, bir onay ve yönetici dahil bypass yasağı tanımlandı. Aynı dosyada eşzamanlı çalışmayın; push öncesi `git pull --ff-only` kullanın. Güncelleme reddedilirse force push yapmayın; değişiklikleri çekip çakışmayı dosya sahibiyle çözün.

```sh
uv run --locked pytest
uv run --locked ruff check .
git status
git add <yalniz-ilgili-dosyalar>
git commit -m "feat: teknik katkı dönüşümünü ekle"
git push origin develop
```

İsteğe bağlı feature dalı kullandıysanız PR hedefi `develop` olmalıdır. Ekipçe doğrulanan sürüm için `develop → main` PR açın ve başka bir ekip üyesinin onayını alın. Force push ve geçmiş
silmeyi varsayılan iş akışı yapmayın. Çakışmada dosya sahibiyle birlikte çözün.

## Tek sahiplik ve inceleme

- Beyza: ham/sosyal olaylar, kimlik/as-of birleştirme, `contracts/types.py` içeriği.
- Zeynep: teknik modül dönüşümü, grafik kurucular, cosine, başlangıç ortamı.
- Nisanur: aday/özellik/etiket, RF eğitimi ve değerlendirme.
- Elif: sosyal metrikler, Louvain, hazır ağ görselleri, ayrılma riski.
- Ömer: öneri motoru, bağlam/pipeline ve UI.

İnceleme döngüsü: Beyza'yı Zeynep, Zeynep'i Nisanur, Nisanur'u Elif,
Elif'i Ömer, Ömer'in UI'sını Beyza inceler. Öneri motorunu ayrıca Elif kontrol eder.
İnceleyen kişi modülün ikinci bir uygulamasını yazmaz.

## Ortak sözleşme değişikliği

`contracts/types.py` alanları Beyza'nın, fonksiyon imzalarının koordinasyonu
Ömer'in sorumluluğudur. Önce `docs/decisions.md` içine neden/etkilenen roller
ve sürüm yazılır; veri tipi, sağlayıcı, tüketici, fixture ve test aynı PR'da
uyumlu güncellenir. `GraphSnapshot` ile `AnalysisContext` birbirinin yerine geçmez.
G0 taslağı henüz ekipçe dondurulmadı; bu onayı `docs/status.md` üzerinde kaydedin.

## Paket değişikliği

Kişi 2 başlangıç ortamını kurar. Daha sonra paket isteyen kişi ilgili sahibiyle
PR açar; `pyproject.toml`, `uv.lock` ve türetilmiş requirements dosyaları birlikte
oluşturulur. Elle yalnız requirements satırı değiştirmeyin.

```sh
uv lock --default-index https://pypi.org/simple
uv export --locked --no-emit-project --no-dev --output-file requirements.txt
uv export --locked --no-emit-project --extra dev --output-file requirements-dev.txt
uv sync --locked --extra dev
```

Yeni alt paket eklenirse `pyproject.toml` içindeki paket listesi de güncellenmeli;
`contracts` kökte ayrı bir Python paketi olarak kuruluyor. Üretilmiş requirements
ve lock dosyasına yerel ayna/kimlik bilgisi eklemeyin.

## Veri ve çıktı paylaşımı

Ham veri, e-posta kanıtları, `.env`, `.venv`, model, cache ve büyük çıktılar Git'e
konmaz. Veri aynı kaynak ve sağlama toplamıyla herkesçe yerelde edinilir.
Kimlik/modül kural taslakları doğrulanmadan gerçek analiz sayılmaz.
Sentetik örnekler etiketli tutulur; gerçek veri eksikken sessiz fallback yapılmaz.
Başlangıç testlerinin geçmesi KAB01–KAB08'in tamamlandığı anlamına gelmez.

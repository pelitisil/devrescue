# Kişi 3 · RxJava ilk PR yorum bağını tahmin etme

Deney kodu `f156faf` · Model `devrescue-rf-242349dcb5783253f117` · Şema 3

**Kilitli testte 10 gözlenmiş yeni bağın 3’ü yakalandı.** Modelin pozitif
işaretlediği 111 çiftin 108’i için arşivde hedef döneme ait bağ görülmedi.
Precision %2,70 ve F1 0,0496 ile düşük kaldı. Az sayıdaki pozitif nedeniyle
tek bir ek doğru pozitif bile test recall değerini 0,10 değiştirir.

## Kaydedilmiş sonuçlar

Kaynaklar teslimdeki `evaluation.json`, `model_card.json` ve
`feature_columns.json` dosyalarıdır. Metrikler altı ondalığa yuvarlandı.
Matrislerde satırlar gerçek arşiv etiketi, sütunlar tahmin, sınıf sırası 0 ve 1’dir.

| Dönem | Eşik | Precision | Recall | F1 | [[TN,FP],[FN,TP]] |
| --- | ---: | ---: | ---: | ---: | --- |
| Doğrulama | 0.2 | 0.111111 | 0.428571 | 0.176471 | [[2200,48],[8,6]] |
| Kilitli test | 0.2 | 0.027027 | 0.300000 | 0.049587 | [[1464,108],[7,3]] |

Doğrulama eşik seçiminde kullanıldı. Kilitli test, yöntem dondurulduktan
sonraki son modele aittir. Test sonucuna göre ayar değiştirilmedi. Farklı
dönemler, az pozitif ve son modelin farklı eğitim kümesi, metrik farkından
tek başına aşırı öğrenme hakkında kesin sonuç çıkarmayı engeller.

## Dönemler, adaylar ve etiketler

Her satırın özellik aralığı [başlangıç, t), hedefi [t, bitiş) olarak
UTC 00.00 sınırlarını kullanır. Sayılar örnekleme öncesi gerçek dönem
kontrolündendir. Eğitim A ve B’nin toplamı model kartıyla, diğer dönemler
değerlendirme dosyasıyla tutarlıdır.

| Dönem | Başlangıç | t | Bitiş | Aday | Pozitif | Negatif |
| --- | --- | --- | --- | ---: | ---: | ---: |
| train_a | 2013-01-01 | 2013-07-01 | 2014-01-01 | 261 | 8 | 253 |
| train_b | 2013-07-01 | 2014-01-01 | 2014-07-01 | 1072 | 5 | 1067 |
| validation | 2014-01-01 | 2014-07-01 | 2015-01-01 | 2262 | 14 | 2248 |
| test | 2014-07-01 | 2015-01-01 | 2015-07-01 | 1582 | 10 | 1572 |

Sağlayıcının `prepare_ml_event_inputs` çağrısı geçmiş bağlamı ve hedef
yorumlarını ayrı sunar. U6, son altı ayın (F6) sosyal düğümleri ile eşlenmiş
teknik geliştiricilerinin birleşimidir. Her u < v çifti bir kez ele alınır.
`history_social_pairs` içindeki tüm t öncesi bağlar, son altı ayda sessiz
kalsalar bile elenir. Hedefte iki yönden en az bir temiz PR yorumu y=1 yapar.
Hedef yorumları geçmişte belirlenen adayları etiketler.

## Altı özellik ve eğitim

Sütun sırası `common_neighbors`, `jaccard`, `common_modules`,
`technical_cosine`, `degree_min`, `degree_max`. İlk iki değer yönsüz F6
komşuluklarının kesişim sayısı ve kesişim/birleşim oranıdır. Teknik özellikler
ortak modül sayısı ve aynı modül sırasındaki katkı vektörlerinin kosinüsüdür.
Son iki değer, benzersiz komşu sayısının |U6|−1’e bölünmesiyle bulunan
derecelerin küçüğü ve büyüğüdür. Yalnız teknik katkısı olan sosyal izoleler
paydaya dahildir. Çift yönü
özellikleri değiştirmez. Boş birleşimde Jaccard, sıfır normda kosinüs sıfırdır.

1. `RandomForestClassifier` için 300 ağaç, `max_depth=8`,
   `min_samples_leaf=2`, `class_weight="balanced_subsample"` ve
   `random_state=42` kullanıldı.
2. Birleşik eğitim havuzunda 1.333 çiftin 13’ü pozitif, 1.320’si negatifti.
   Tüm pozitifler ve en fazla beş katı negatif (seed 42) alındı. Seçilen
   78 satırın A bölümünde 8 pozitif ve 17 negatif, B bölümünde 5 pozitif
   ve 48 negatif vardı. Doğrulama ve testte tüm adaylar korundu.
3. Tam doğrulama kümesinde 0.1’den 0.9’a 0.1 aralıkla incelenen eşiklerde
   en yüksek F1, eşitlikte daha yüksek eşik kuralı uygulandı. Kayıtlı eşik 0.2.
4. Son eğitimde aynı 78 satıra 2.262 doğrulama satırı eklendi.
   Toplam 2.340 satırın 27’si pozitif, 2.313’ü negatifti. Test satırları
   eğitime katılmadı. Kaydedilen model bu son RF’dir.

## Sonuçların sınırları

- **Yorum kapsamı.** Kaynakta `observed_until=null` ve
  `label_horizon_status=INCOMPLETE_HORIZON` korunur. Onaylı varsayım
  `coverage_status=assumed`, `coverage_basis=last_pr_created_at_proxy` ve
  `assumed_observed_until=2015-08-04T23:04:06Z` değerlerini kullanır.
  Son PR açılışı yorumların eksiksiz toplandığını kanıtlamaz. Negatif, hedef
  aralıkta ilişkinin arşivde gözlenmediği anlamına gelir. Metrikler bu
  varsayıma bağlıdır.
- **Kimlik.** `retrospective_sha_standardization` ile 2026-12-06’da gözlenen
  `rxjava-sha-account-2026-12-06-v1` eşlemeleri geriye dönük uygulandı.
  Bu eşlemelerin geçmiş kesimlerde bilindiği varsayılamaz. Zaman sınırı
  testleri tüm olası sızıntıları dışlamaz.
- **Kaynak kalitesi.** Dört kesim de `partial`. Çözülemeyen teknik kayıtlar,
  bilinmeyen modüller ve silme belirsizliği bulunuyor. Kartta dönem başına
  kaynak manifesti ve yapılandırma özetleri ile SHA referans özeti var.
  `source_file_version`, `identity_map_version` ve `real_data_integration`
  alanları null. Ayrı sürüm değerleri sonradan doldurulmadı.

## PairScore ve güvenilir yerel kullanım

`pair_scores.json` içindeki örnekler C=2015-08-06T00:00:00Z kesiminde aynı
modelin F6 girdilerine uygulanmasını gösterir. Üç uygun çiftin skoru
kalibre edilmemiş pozitif sınıf çıktısıdır. Geçmiş bağı olan
`dev:abersnaze` ve `dev:akarnokd` için skor null’dır. Liste sıralama amacı
taşımaz. C sonrası iş birliğini veya risk azalmasını doğrulamaz.

ZIP’in SHA-256 özetini güvenilir bir kanaldan karşılaştırın. Açtıktan sonra
`SHA256SUMS` içindeki dosya özetlerini kontrol edin. Joblib yüklemek kod
çalıştırabilir. Yalnızca kaynağı güvenilir yerel modeli, üç JSON yan dosyası
aynı dizindeyken yükleyin. Deney ortamı Python 3.12.10, NumPy 2.5.5,
scikit-learn 1.9.1 ve SciPy 1.18.1 kullandı. Proje kökünde kilitli bağımlılıkları
ve projeyi kurun (`uv sync --frozen`). Aşağıdaki örnek ZIP’in
`artifacts/person3` dizinine açıldığını varsayar.

```python
from devrescue.ml.artifacts import load_model_bundle

bundle = load_model_bundle("artifacts/person3/evaluation_model.joblib")
assert bundle.model_id == "devrescue-rf-242349dcb5783253f117"
assert bundle.model_card["threshold"] == 0.2
```

## Deneyi çalıştırma yolu

**Bu komut eğitim, eşik seçimi ve kilitli değerlendirme yapar.** Mevcut
teslimi kullanmak için çalıştırmayın. Yalnız yetkilendirilmiş temiz bir
yeniden üretim koşusu içindir. Deney kodu `f156faf` ile teslimdeki
`scripts/train_ml.py` dosyasını aynı proje ağacında kullanın. Depo kökünde
`docs/source_manifest.json` içindeki dört kaynak dosyası ve harici sabit SHA
dizininde `manifest.json`, `sha_identity_reference_v1.json`,
`sha_identity_reference_v1.csv` gerekir. PowerShell ortamında
`DEVRESCUE_SHA_REFERENCE_DIR` değerini bu dizine ayarlayın.

```powershell
.venv\Scripts\python.exe -m scripts.train_ml --sha-reference-dir "$env:DEVRESCUE_SHA_REFERENCE_DIR" --assume-last-pr-coverage
```

Komut `config/default.json`, `config/splits.json` ve `config/ml.json`
kullanır. Varsayım açıkça seçilmelidir. `artifacts/ml` altında model veya
üç yan dosyadan biri varsa veri yüklemeden durur. Çalıştırma komutunun
bağlantıları taklit girdilerle sınandı. Bu teslimde deney tekrarlanmadı.

## KAB02 · Kişi 3’ün bağımsız grafik ve kosinüs incelemesi

`f156faf` sürümünde Kişi 2’nin `graphs/builders.py` ve
`graphs/similarity.py` kodu ile `ml/features.py` çağrısı incelendi.
Aşağıdaki mevcut sentetik testler çalıştırıldı.

| Kanıt | Gözlem |
| --- | --- |
| `tests/graphs/test_builders.py` | A→B iki, B→A üç yorum yönsüz ağırlığı 5 yapıyor. Ortak modül sosyal bağ üretmiyor. Aynı commit ve modüldeki dosyalar katkıyı çoğaltmıyor. F6 yalnız teknik katkısı olan geliştiricileri koruyor. |
| `tests/graphs/test_similarity.py` | Ortak yardımcı simetrik. Boş ve sıfır vektörlerde 0 döndürüyor. Farklı uzunluk ve sonlu olmayan girdileri reddediyor. |
| `tests/ml/test_features.py` | ML iki vektörü aynı modül sırasında kuruyor. Elle hesaplanan altı özellik, yön simetrisi ve izolelerin derece paydasına katılması sınandı. |
| `tests/integration/test_graph_ml_scoring.py::test_future_events_do_not_change_past_candidates_or_features` | Kesim anında ve sonrasında eklenen sentetik olaylar geçmiş adayları ve özellikleri değiştirmedi. |

İncelenen örneklerde KAB02’nin grafik ve kosinüs beklentileri karşılandı.
Bu inceleme gerçek arşivden grafikleri yeniden üretmeyi, merkeziyet
metriklerini veya arayüzü kapsamıyor.

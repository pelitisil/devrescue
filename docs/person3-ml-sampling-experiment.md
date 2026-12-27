# Kişi 3 · Negatif örnekleme için 5× ve 10× karşılaştırması

**Durum · Tamamlandı.** 10× koşulunda iyileşme görülmedi. Mevcut 5×
teslimi korundu. Önceden belirlenen plan gereği başka oran denenmeyecek.

## Soru ve kapsam

Eğitimde tutulan negatif sayısı değiştiğinde, aynı eşik seçme kuralıyla
doğrulama precision, recall ve F1 değerleri nasıl değişiyor? Her koşulun
eşiği ayrı seçildi. Her iki koşulda da aynı 2.262 doğrulama satırı hem
eşik seçiminde hem sonuçların raporlanmasında kullanıldı.

## Kaydedilmiş doğrulama sonuçları

Kaynaklar `artifacts/ml-negative-ratios/5x.json` ve
`artifacts/ml-negative-ratios/10x.json` dosyalarıdır. 5× koşulunun eşiği
ve dört hata matrisi hücresi önceden belirlenen değerlerle eşleşti
(`baseline_matches=true`).

| Koşul | Eğitim pozitif | Eğitim negatif | Eşik | Precision | Recall | F1 | TP | FP | FN | TN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5× | 13 | 65 | 0.2 | 0.1111111111111111 | 0.42857142857142855 | 0.17647058823529413 | 6 | 48 | 8 | 2200 |
| 10× | 13 | 130 | 0.1 | 0.10416666666666667 | 0.35714285714285715 | 0.16129032258064516 | 5 | 43 | 9 | 2205 |

10× koşulunda yanlış pozitif (FP) sayısı 5, doğru pozitif (TP) sayısı
1 azaldı. Precision, recall ve F1 düştü. Eşikler farklı olduğu için bu
karşılaştırma sabit bir eşikteki değişimi ölçmez. Sonuçlar bağımsız test
başarısını göstermez, aşırı veya yetersiz öğrenme konusunda kesin bir
teşhis sağlamaz ve tüm veri sızıntısı olasılıklarını dışlamaz.

## Önceki salt okunur incelemeler

Bu bulgular önceki kontrollerden aktarıldı. Kontroller tekrarlanmadı.

- Eğitim A+B’de 13 pozitif vardı. Dönemler arasında özellik değerlerinde
  farklılıklar gözlendi.
- Eğitim A’da 24 zor negatifin 2’si seçildi. Seçilme oranı zor negatiflerde
  %8,3, Eğitim A’daki tüm negatiflerde %6,7 idi. Bu gözlem sistematik
  dışlama veya örnekleme hatası kanıtı oluşturmaz.
- Bağımsız denetimde 1.333 adayın ve etiketinin karşılaştırmasında uyuşmazlık
  görülmedi. 7.998 özellik değerinde tolerans dışında fark bulunmadı.

## Verinin ayrılması

| Dönem | F6 başlangıcı | Kesim | Hedef sonu | Pozitif | Negatif | Kullanım |
| --- | --- | --- | --- | ---: | ---: | --- |
| train_a | 2013-01-01 | 2013-07-01 | 2014-01-01 | 8 | 253 | Eğitim havuzu |
| train_b | 2013-07-01 | 2014-01-01 | 2014-07-01 | 5 | 1067 | Eğitim havuzu |
| validation | 2014-01-01 | 2014-07-01 | 2015-01-01 | 14 | 2248 | Tam dağılımda skor ve eşik |

Tüm sınırlar UTC 00.00’dır. Özellik aralığı [başlangıç, kesim), hedef
aralığı [kesim, hedef sonu) biçimindedir. Script yalnız bu üç dönem için
`prepare_ml_event_inputs` çağırır. Mevcut `_assemble` yardımcısına yalnız bu
dönemler verilir. Her kesimde U6 adayları ve geçmiş bağlar o kesimin
bağlamından gelir. Hedef yorumları yalnız sabit adayları etiketler.
Kilitli dönem hazırlanmaz. Teslim modeli ve değerlendirme dosyaları okunmaz.

Girdi sırası `common_neighbors`, `jaccard`, `common_modules`,
`technical_cosine`, `degree_min`, `degree_max` olarak korunur. Kimlik,
kesim ve etiket özelliklere dahil edilmez. Ek dönüşüm uygulanmaz.

`retrospective_sha_standardization` sabit SHA eşlemelerini geriye dönük
uygular. Eşlemelerin geçmişte erişilebilir olduğu sonucuna varılamaz.
Kaynakta `observed_until=null` ve `INCOMPLETE_HORIZON` korunur.
`coverage_status=assumed`, `coverage_basis=last_pr_created_at_proxy` ve
`assumed_observed_until=2015-08-04T23:04:06Z` onaylı varsayımdır.
Negatif etiket, ilişkinin hedef aralıkta arşivde gözlenmediği anlamına gelir.

## Önceden belirlenen sabit protokol

1. A+B havuzundaki 13 pozitifin tümü tutulur. 1.320 negatif
   `(cutoff, u, v)` sırasına dizilir. Her koşulda ayrı bir
   `random.Random(42).sample` çağrısı ile yerine koymadan seçim yapılır.
   5× için 65 negatif (78 satır), 10× için 130 negatif (143 satır)
   kullanılır. Aynı seed iki örneklemin iç içe olmasını gerektirmez.
   Birleşik örnek kesim ve çift sırasına dizilir.
2. Her koşulda yeni bir `RandomForestClassifier` yalnız seçilmiş A+B
   satırlarında bir kez eğitilir. Parametreler `n_estimators=300`,
   `max_depth=8`, `min_samples_leaf=2`, `class_weight="balanced_subsample"`
   ve `random_state=42` olarak sabittir.
3. Tüm 2.262 doğrulama satırında pozitif sınıf skoru hesaplanır. Skor
   eşiğe eşitse pozitif sayılır. 0.1 ile 0.9 arasında 0.1 adımlı dokuz
   eşikten F1’i en yüksek olan, eşitlikte daha yüksek eşik seçilir.
4. **5× kontrolü** için önceden bildirilen eşik 0.2, TP 6, FP 48,
   FN 8, TN 2200 değerlerinin tamamı aranır. Tek bir farkta bile
   gözlenen değerler kaydedilir ve 10× başlamadan işlem durur.
   Uyum sağlamak için ayar değiştirilmez.
5. Eşleşme varsa yalnız 10× çalıştırılır. Sonuç kötüleşse bile saklanır.
   Ek oran, seed veya parametre aranmaz. Doğrulamayla yeniden eğitim,
   otomatik model seçimi ve model kaydı yapılmaz.

## Çalıştırma ve inceleme

Proje kökünde yalnız sentetik kontroller için:

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests/ml/test_compare_ml_sampling.py
```

Tamamlanan deneyin çalıştırma komutu aşağıda kayıt amacıyla verilmiştir.
Komut doğrulanmış kaynak arşivini,
projenin kilitli ortamını ve harici sabit SHA dizinini gerektirir.

```powershell
.venv\Scripts\python.exe -m scripts.compare_ml_sampling --sha-reference-dir "$env:DEVRESCUE_SHA_REFERENCE_DIR" --assume-last-pr-coverage
```

`artifacts/ml-negative-ratios` önceden varsa komut veri yüklemeden durur.
Yeni dizin başta oluşturulur. Erken hata durumunda boş veya kısmi kalabilir.
`5x.json` ve koşul sağlanırsa `10x.json` yalnız yeni dosya olarak yazılır.
Her kayıt kaynak ve kapsam bilgisini, RF ayarlarını, sınıf sayılarını,
dokuz F1 değerini, seçilen eşiği, precision, recall, F1 ve TP/FP/FN/TN
sayılarını içerir. 5× kaydı ayrıca beklenen değerleri ve eşleşme durumunu
gösterir. Önceki teslimde hiçbir dosya güncellenmez.

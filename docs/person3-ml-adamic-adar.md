# Adamic–Adar ön incelemesi

**Durum · Tamamlandı.** AA modele eklenmedi. AA kullanılarak eğitim yapılmayacak.

## Kayıtlı sonuçlar

`artifacts/ml-adamic-adar/summary.json` kaydında, altı özellikte aynı
görünen ve iki etiketi de içeren gruplar için şu sonuçlar yer alıyor.

| Dönem | Karışık grup | Tam ayrışan | Kısmi ayrışan | Değişmeyen | Ayırt edilemeyen zıt etiketli satır çiftleri (önce → sonra) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Eğitim A | 7 | 2 | 0 | 5 | 24 → 21 |
| Eğitim B | 0 | 0 | 0 | 0 | 0 → 0 |
| Birleşik A+B | 7 | 2 | 0 | 5 | 24 → 21 |

Eğitim B’de başlangıçta karışık grup bulunmadığından bu dönemde ayrışma
değerlendirilemedi. Eğitim A’daki ayrışma tahmin başarısında artış göstermez.
`artifacts/ml-adamic-adar/sha256.json` kaydında model, üç JSON yan dosyası
ve iki ZIP’in koşu öncesi ve sonrası SHA-256 değerleri eşleşiyor.

## Yöntem

Amaç, mevcut altı özellikte aynı görünen zıt etiketli eğitim satırlarının
Adamic–Adar (AA) ile ne ölçüde ayırt edilebildiğini betimlemektir.

- Yalnız örnekleme öncesi `train_a` ve `train_b` kullanılır. Her satırın
  F6 penceresi kendi kesiminden önceki altı takvim ayıdır. Kesim hariçtir.
  Mevcut sağlayıcı, adaylar, etiketler ve altı özellik korunur. AA ayrı
  hesaplanır ve `FEATURE_COLUMNS` içine eklenmez.
- Karşılıklı sosyal kenarlar tek komşuluk sayılır. Ağırlıklar kullanılmaz,
  öz döngüler reddedilir. Yalnız teknik katkısı olan geliştiriciler U6’da kalır.
  Her ortak komşu w için katkı `1 / ln(degree(w))` olur. İki farklı düğümün
  ortak komşusunun en az iki benzersiz komşusu vardır. Boş toplam sıfırdır.
- Geriye dönük SHA kimlik standardizasyonu ve onaylı son PR açılışı varsayımı
  korunur. `observed_until=null` kalır. Negatif etiket, hedef aralıkta bağın
  arşivde gözlenmediğini belirtir.

## Ölçüm

A, B ve birleşik A+B için pozitif ve negatif AA dağılımları ayrı raporlanır.
Her sınıf için satır sayısı, varsa sıfır sayısı, minimum, medyan, ortalama
ve maksimum verilir. Birleşik özette dönemler arası satırlar da karşılaştırılır.

Altı özelliğin her biri için `math.isclose` kullanılır. Mutlak ve göreli
toleranslar `1e-12` değerindedir. Tüm bileşenleri yakın vektörler bağlanır.
Bağlantı zincirleri aynı grupta tutulur. Böylece yuvarlama sınırları yapay
ayrım yaratmaz. Her iki etiketi içeren gruplarda aynı yakınlık kuralı
sıralı AA değerlerine uygulanır.

Bir grupta p pozitif ve n negatif varsa başlangıçta p × n zıt etiketli
satır çifti vardır. AA alt gruplarında kalan çiftler aynı kuralla sayılıp
toplanır. Kalan sayı sıfırsa tam, sıfır ile başlangıç arasında ise kısmi
ayrışma vardır. Sayı değişmediyse grup ayrışmamıştır. Bu ölçüm bir karar
eşiği veya tahmin başarısı vermez. Aşırı ya da yetersiz öğrenme hakkında
sonuç çıkarılmaz.

## Çalışma sınırları

Tamamlanan incelemenin komutu kayıt amacıyla verilmiştir.

`python -m scripts.audit_adamic_adar --sha-reference-dir <harici-dizin> --assume-last-pr-coverage`

Doğrulama ve kilitli dönem hazırlanmaz. Model yükleme, eğitim,
tahmin veya eşik seçimi yapılmaz.

Yeni `artifacts/ml-adamic-adar/` dizini önceden varsa işlem durur.
Model, üç JSON yan dosyası ve `artifacts/` altındaki tüm ZIP dosyaları
yalnız SHA-256 karşılaştırması için bayt olarak okunur. Önceki ve sonraki
özetler `sha256.json` içine yazılır. Eşleşme sağlanırsa `summary.json`
oluşturulur. Çıktılar toplulaştırılmıştır ve mevcut dosyaların üzerine yazılmaz.

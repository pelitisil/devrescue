# Yorum yoğunluğu tanısı

**Train A+B salt okuma tanısı tamamlandı.**

## Kayıtlı bulgular

`artifacts/ml-comment-intensity/summary.json` kaydına göre Train A’da
mevcut altı özellikte karışık etiketli 7 grubun 3’ü yorum yoğunluğuyla
tam, 4’ü kısmen ayrıştı. Ayırt edilemeyen zıt etiketli satır çiftlerinin
sayısı 24’ten 7’ye düştü. Train B’de başlangıçta karışık grup bulunmadığı
için bu dönemde ayrışma değerlendirilemedi.

| Dönem | F6 temiz PR yorumu | Pozitif çiftlerde yoğunluk medyanı | Negatif çiftlerde yoğunluk medyanı |
| --- | ---: | ---: | ---: |
| Train A | 226 | 4,5 | 1 |
| Train B | 510 | 22 | 2 |

Her iki dönemde de temiz yorum sayımları F6 yönlü sosyal grafiğinin
kenar ağırlıklarıyla eşleşti.

Train A’daki aynı 7 grupta [Adamic–Adar (AA)](person3-ml-adamic-adar.md)
ile 2 grup tam ayrışmış, 5 grup değişmeden kalmıştı. Ayırt edilemeyen
24 zıt etiketli satır çiftinden AA ile 21’i, yorum yoğunluğuyla 7’si kaldı.
Bu fark yalnız eğitim satırlarındaki betimleyici ayrışmayı gösterir.
Tahmin başarısında artış veya genelleme kanıtı sunmaz.

## Formül ve veri kapsamı

Yalnız örnekleme öncesi Eğitim A ve B incelenir. Her kesimde sağlayıcının
temiz PR yorumları [kesim − 6 takvim ayı, kesim) aralığına süzülür.
Her yorumda yorumcuya ve PR sahibine birer katılım yazılır. Aynı PR’a
ait farklı temiz yorumlar ayrı sayılır. PR açılışı ek katkı sağlamaz.
Mükerrer ve öz yorum temizliğini ortak sağlayıcı yapar.

Her geliştiricinin katılım sayısı S(d), F6 yönlü grafiğindeki gelen ve
giden ağırlıkların toplamıyla karşılaştırılır. Yönlü çiftlerin olay sayıları
da ayrı denetlenir. Fark varsa işlem durur. Yalnız teknik katkısı olan
geliştiriciler sıfır katılımla U6’da kalır. Çift için tek ek sayı
`min(S(u), S(v))` olur. Mevcut adaylar, etiketler ve altı özellik korunur.
Etiketler yalnız özetlerin ve karışık grupların oluşturulmasında kullanılır.

## Önceden belirlenen ölçüm

A, B ve birleşik A+B için pozitif ve negatif satırların sayısı, sıfır sayısı,
minimum, medyan, ortalama ve maksimum raporlanır. Birleşik özette farklı
dönemlerin satırları da karşılaştırılır. Her satırın yoğunluğu kendi
kesiminden gelir.

Altı bileşenin tamamında `math.isclose` ile mutlak ve göreli `1e-12`
toleransında yakın olan vektörler bağlanır. Bağlantı zincirleri aynı grupta
tutulur. Grup içinde sıralanan yoğunluklara aynı komşuluk kuralı uygulanır.
Önceden yuvarlama yapılmaz. Her karışık grupta başlangıçtaki zıt etiketli
satır çifti sayısı pozitif ve negatif adetlerinin çarpımıdır. Yoğunluk
alt gruplarında kalan çarpımların toplamı sıfırsa tam, azalmış ama pozitifse
kısmi ayrışma vardır. Aynı kaldıysa ayrışma yoktur.

## Sınırlar ve koruma

Geriye dönük SHA kimlik standardizasyonu ve onaylı son PR açılışı
varsayımı korunur. `observed_until=null` kalır. Negatif, hedef aralıkta
bağın arşivde gözlenmediği anlamına gelir. Bu betimsel ölçüm tahmin başarısı,
genelleme, aşırı veya yetersiz öğrenme hakkında kanıt sunmaz.

Kayıtlı `artifacts/ml-comment-intensity/sha256.json` kontrolü başarılıdır.
Modelin, üç JSON yan dosyasının ve iki teslim ZIP’inin koşu öncesi ve
sonrası SHA-256 değerleri eşleşti. Mevcut model, eşik, test sonucu ve
altı özellik değişmedi. Yorum yoğunluğu modele eklenmedi. Sonraki eğitim
deneyini ekip ayrıca planlayacak. Deney otomatik başlatılmayacak.

Tamamlanan tanının çalıştırma komutu kayıt amacıyla verilmiştir.

`python -m scripts.audit_comment_intensity --sha-reference-dir <harici-dizin> --assume-last-pr-coverage`

AA betiğinden yalnız ortak özet ve dosya bütünlüğü yardımcıları
ile tolerans alınır. AA hesabı, doğrulama ve kilitli dönem hazırlığı,
eğitim, tahmin veya eşik seçimi yapılmaz.

`artifacts/ml-comment-intensity/` mevcutsa işlem başlamaz. Model, üç JSON
yan dosyası ve `artifacts/` altındaki ZIP’lerin önceki ve sonraki SHA-256
değerleri `sha256.json` dosyasına kaydedilir. Kontroller geçerse yalnız
toplulaştırılmış `summary.json` yazılır. Mevcut çıktılar üzerine yazılmaz.

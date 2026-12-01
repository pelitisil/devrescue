> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1H1x_yBBr9eQzmMMt3S_Mr4WxNSmnj_RhXXS-AQIr69M/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Kişi 3 Makine Öğrenmesi PRD

Nisanur Gören için önerilen rol | Sürüm 1.3 | 1 Aralık 2026

Bu belge kaynak proje raporuna ve Ortak PRD 1.3’e bağlıdır. Ürün,gelecekteki ilk yönsüz PR yorum etkileşimini tahmin eden,zaman ayrımı doğru kurulmuş eğitimli Random Forest ve değerlendirme raporudur. Kural tabanlı yedek nihai RF teslimi yerine geçmez.

## 1 Sahiplik ve iş yükü

src/devrescue/ml,split tanımları,aday çiftler,etiketler,altı özellik,eğitim/eşik/değerlendirme,model kartı ve PairScore bu role aittir.

| Paket | İş | Puan |
| --- | --- | --- |
| M1 | Dönemler adaylar ve etiketler | 6 |
| M2 | Altı simetrik özellik ve PairScore | 5 |
| M3 | Tek RF eğitimi eşik ve değerlendirme | 5 |
| M4 | Sızıntı testleri ve model kartı | 5 |
| M5 | Rapor ve teknik grafik incelemesi | 3 |

Toplam 24 göreli puandır. Zorunlu tek RF ayarı vardır; önceki sürümdeki ikinci model denemesi,ayrı operational_model ve P@3/R@3 teslim şartı değildir. Yeni algoritma veya DL eklenmez.

## 2 Kesin fonksiyon ve veri akışı

build_temporal_dataset(clean_events,split_spec) → TemporalDataset; train_and_evaluate(dataset,config) → ModelBundle; score_pairs(context,pairs,model) → PairScore listesi uygulanır. score_pairs AnalysisContext alır,GraphSnapshot alıyormuş gibi adlandırılmaz.

Her kesimde Kişi 1’in get_events_asof(clean_events,t) fonksiyonu kullanılır; ardından Kişi 2’nin build_snapshot(...,purpose="ml") çağrılır. Bu rol ham kimlik eşleme veya grafik kurucuyu yeniden yazmaz.

Teknik cosine,Kişi 2’nin ortak yardımcısıyla F6 vektörlerinden hesaplanır. Önerideki 12 aylık cosine’a bu rol karar vermez. history_social_pairs bağlamdan gelir ve tüm gözlenebilir C öncesi bağı gösterir.

## 3 Dönem ve hedef

Eğitim A: özellik 01.01.2013–01.07.2013,hedef 01.07.2013–01.01.2014. Eğitim B: özellik 01.07.2013–01.01.2014,hedef 01.01.2014–01.07.2014.

Doğrulama: özellik 01.01.2014–01.07.2014,hedef 01.07.2014–01.01.2015. Kilitli test: özellik 01.07.2014–01.01.2015,hedef 01.01.2015–01.07.2015. Başlangıç dahil,bitiş hariç ve tüm tarihler UTC 00.00’dır.

Adaylar yalnız t öncesi F6 döneminde aktif U6 içindeki u<v çiftleridir; tüm geçmişte mevcut sosyal bağı olanlar elenir. Eski bağ son altı ay sessiz olsa da yeni sayılmaz. Hedefte iki yönden en az bir temiz yorum y=1 yapar. Gelecekteki kullanıcı aday olamaz.

Özellik sırası common_neighbors,jaccard,common_modules,technical_cosine,degree_min,degree_max’tır. Aynı çift ters sırada aynı özellikleri verir. Boş komşulukta Jaccard=0,sıfır normda cosine=0’dır. Gelecek olay,eşleme,rename ve aktivite geçmiş X’e giremez.

## 4 Eğitim ve kullanım

Ortak PRD’deki RF parametreleri ve seed=42 kullanılır. Eğitimde tüm pozitifler,en fazla 5 kat negatif alınır ve sınıf ağırlığı uygulanır. Doğrulama/test tam aday dağılımındadır. Dönüşüm eklenirse yalnız eğitim verisine fit edilir.

Eşik doğrulama F1’ine göre seçilir; eşitlikte yüksek eşik. Yöntem dondurulduktan sonra Eğitim A+B+Doğrulama ile fit edilip test bir kez açılır. Zorunlu rapor Precision,Recall,F1,confusion matrix ve sınıf sayılarıdır.

Testte yüksek skor garanti değildir. İki sınıf oluşmaması veya hedef dönemin eksikliği tamamlanma engelidir; önce veri kuralları doğrulanır. RF’siz gerçek öneriyi tamamlanmış model diye sunma. Geliştirme sahte sağlayıcısı ayrı etiketlidir.

Aynı evaluation_model,C’deki F6 özelliklerinde çıkarım için kullanılır. Geçmiş test sonucu ile C’de henüz gözlenemeyen gelecek başarı ayrı tutulur. Mevcut bağ çifti RF’ye alınmaz; kapsam dışı çift/model uyumsuzluğu score=null ve neden döner.

## 5 Test ve teslim kanıtları

KAB03 kapsamında gelecek olay/kanıt geçmiş aday ve özellikleri değiştirememeli; t anındaki olay geçmişe girmemeli; iki yön aynı etiketi vermeli; train örneklemesi val/testi azaltmamalı; test y değişimi yöntem/eşik seçimini değiştirmemelidir.

İki sınıf yok,pozitif yok,aday yok,model yok ve özellik sürümü uyumsuz durumları açıklanmalıdır. Kaydet/aç sonrası sütun sırası ve seed ile skorlar tekrar üretilmelidir.

evaluation_model,model_card,evaluation.json,feature_columns ve PairScore örnekleri teslim edilir. Model kartında kaynak/kurallar sürümü,tüm dönemler,sınıf ve örnekleme sayıları,eşik,parametreler,seed,paket sürümleri ve sınırlılıklar bulunur.

## 6 Takvim ve tamamlandı ölçütü

G0 split dosyası ve sahte sağlayıcı; G1 gerçek veri yeterlilik kontrolü; G2 train/validation ve sızıntı testleri; G3 tek test raporu ve gerçek sağlayıcı; G4 sunum provası tamamlanır.

Kişi 5 öneri motorunda fixture skor sağlayıcısıyla modeli beklemeden ilerler; Kişi 4 metrik ve ayrılma simülasyonunu fixture grafiklerle geliştirir. UI eğitim başlatmaz. Kişi 3’e ham temizlik, modül eşleme, grafik kurucular veya cosine uygulaması eklenmez. Bağımsız incelemesi Kişi 2’nin teknik/grafik kodudur; bu rolü Kişi 4 inceler.

Eğitimli RF,zamansal test raporu,skor yüzeyi ve ML yöntem/sınırlılık bölümü tamamlanmadan bu rol bitmiş sayılmaz. İş birliğinin gerçekten gerçekleştiği veya bilgi kaybının yüzde olarak azaldığı bu modelden çıkarılmaz.


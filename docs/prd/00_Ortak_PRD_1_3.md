> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1heDQeeYHXYMkWoQHQmnl8CKqRyuL0ziLDSTDOWuEmVA/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Ortak PRD

Sürüm 1.3 | 1 Aralık 2026 | Beş kişilik ekip

DevRescue, ReactiveX/RxJava arşivindeki PR yorum etkileşimleri ve modül bazlı commit katkıları üzerinden varsayımsal geliştirici ayrılma riskini inceler. Random Forest bağlantı tahmini ile sosyal yakınlık, teknik yakınlık ve modül riskini birleştirerek kişi henüz projedeyken uygulanabilecek en fazla üç önleyici iş birliği önerisi üretir. Sonuçlar Python ve Streamlit ile gösterilir.

Bu sürüm, önceki 1.0, 1.1 ve 1.2 PRD görev dağılımlarının yerine geçer. Kaynak proje raporu kapsamın üst belgesidir. 1.3 güncellemesinde yalnız GitHub başlangıç yapısı Kişi 2’ye aktarılmıştır; veri, yöntem, dönemler ve formüller korunmuştur.

Kaynak proje raporu: https://docs.google.com/document/d/18LZqdbXTEM29T6VsJeZ4plWFUUA_8t2V/edit

## 1 Kapsam ve belge önceliği

Öncelik sırası kaynak proje raporu, bu ortak PRD, kişi PRD’leri ve koddur. Bu PRD, raporda tanımlanmayan uygulama ayrıntılarını sabitler; rapordaki veri kaynağını, ağ anlamını, RF modelini veya modül önceliğini değiştirmez. Uygulama tercihi ile rapordaki gereksinim her zaman ayırt edilir.

Zorunlu ürün, kaynak verinin yeniden üretilebilir dönüşümü, sosyal ve teknik ağlar, rapordaki metrikler, zamansal RF deneyi, düğüm çıkarma simülasyonu, açıklanabilir 0–3 öneri ve Streamlit arayüzüdür. Kaynak hazır SNet arşivi ve içindeki ReactiveX-RxJava.json dosyasıdır. truck_factors.json depo düzeyinde referanstır.

Yeni GitHub verisi toplama, scraping, başka depo/veri setine geçme, NLP, GNN, derin öğrenme, yeni bir model ailesi, gerçek görev atama, ileti gönderme, kullanıcı hesabı, veritabanı ve buluta dağıtım kapsam dışıdır. Ek çap ve ortalama yol analizi zorunlu değildir. Görsel animasyon ve ikinci bir eğitim modeli teslim şartı değildir.

Rapor kapsamını değiştiren karar ekipçe kaydedilmeden uygulanmaz; ders gereksinimi etkileniyorsa danışmanla netleştirilir. Başarı sonucunu yükseltmek için yöntem sessizce değiştirilemez.

## 2 Roller ve tek sahiplik

| Rol ve kişi | Tek sahip olduğu iş | Puan |
| --- | --- | --- |
| Kişi 1 Beyza Ayan | Ham sosyal veri ve kimlik eşleme | 24 |
| Kişi 2 Zeynep Işıl Pelit | Teknik veri grafik kurucular ve repo başlangıcı | 26 |
| Kişi 3 Nisanur Gören | Zamansal ML ve RF değerlendirmesi | 24 |
| Kişi 4 Elif Nur Aydın | Sosyal metrikler görseller ve ayrılma riski | 24 |
| Kişi 5 Ömer Faruk Bakırcı | Öneri motoru ve Streamlit entegrasyonu | 22 |

Atamalar rapordaki isim sırasına göre öneridir; rol paketleri kişiler arasında bütün olarak değiştirilebilir. 1.2’de çekirdek işler 24’er göreli puanla planlanmıştır. Repo başlangıcının aktarılmasıyla tek seferlik 2 puan Kişi 5’ten Kişi 2’ye geçer: Kişi 2 toplam 26, Kişi 5 toplam 22, diğer roller 24 puandır. Bunlar süre garantisi değil planlama tahminidir.

Tek sahiplik: Kişi 1 ham veri, sosyal olay temizliği ve kimlik eşleme; Kişi 2 modül eşleme, teknik katkı dönüşümü, grafik kurucular ve ortak cosine; Kişi 3 zamansal ML, eğitim ve değerlendirme; Kişi 4 sosyal metrikler, topluluklar, ağ görselleri ve ayrılma riski; Kişi 5 öneri sıralaması, Streamlit ve orkestrasyondan sorumludur. Hiçbir algoritmanın ikinci bir uygulaması yazılmaz.

Denge, yalnız eşit puanla değil iş aktarımıyla kurulmuştur. Kişi 1’den teknik modül dönüşümü 2’ye; 2’den sosyal metrikler ve görseller 4’e; 4’ten öneri motoru 5’e aktarılmıştır. Kişi 5 hazır görselleri arayüze yerleştirir; onları yeniden çizmez. Kişi 3 tek RF deneyi yapar ve hazır veri/grafik/cosine yüzeylerini tüketir. ML kavramsal olarak zor kalabilir; gerçek süreler G1 ve G2’de değerlendirilir. Gecikmede bağımsız test/rapor işleri devredilir, ana algoritma sahipliği çoğaltılmaz.

## 3 Veri kaynağı ve doğrulama

Kaynak raporun referans değerleri 3.015 commit, 1.469 PR ve 5.645 ham PR yorumudur. Temiz tarihsel sosyal ağ için 167 düğüm, 404 yönlü kenar ve 2.409 yorum; teknik ağ için 95 geliştirici, 56 modül ve 393 kenar; ortak geliştirici sayısı 91 bildirilmiştir. Kaynak kod commit eşleşmesi 2.480/2.487’dir. Bunlar bu PRD hazırlanırken yeniden hesaplanmış sonuçlar değildir.

Ham/sosyal sayıları Kişi 1, modül/teknik katkı sayıları Kişi 2, grafik sayıları Kişi 2 ve metrik doğrulamaları Kişi 4 hesaplar. Kişi 1 bu modüllerin kalite çıktılarını tek raporda toplar; diğerlerinin dönüşümünü yeniden yazmaz. Beklenen, bulunan, fark ve gerekçe gösterilir. Sayılara uydurmak için veri değiştirilmez; tarih, yorum türü, rename, merge ve kimlik farkları açıklanır.

Gerçek JSON alan yolları, tarih alanları, PR yazarları, commit yazarları, dosya listeleri ve rename kanıtı ilk veri kontrolünde doğrulanır. commit zamanı için kullanılan ham alan ve varsa yedek alan manifestte sabitlenir. Veri eksikliği teknik ağı veya RF’yi engelliyorsa bu durum teslimden önce çözülmesi gereken engeldir; eksik bileşen tamamlanmış sayılmaz.

Ham veri değişmez tutulur. Kaynak URL/DOI, dosya adı, sürüm, boyut, yerel SHA256 ve dönüşüm kuralları manifestte kaydedilir. İnternetten veri indirme adımından sonra analiz yerelde tekrar üretilebilir. Ham arşiv Git’e eklenmez. Veri kaynağına ve lisansına raporda atıf yapılır.

## 4 Temizlik kimlik ve modül kuralları

Sosyal olay PR yorum yapan geliştiriciden PR yazarına yönelir; gerçek yorum yanıtı veya resmî review ilişkisi çıkarıldığı iddia edilmez. Kaynak raporda reviews alanının boş olduğu belirtilmiştir; gerçek arşivde kontrol edilir.

Bot listesi kaynak rapordaki cloudbees-pull-request-builder, ghost ve teknik taraftaki bob t builder kayıtlarından başlar; gerçek login/yazar anahtarları ham dosyayla doğrulanır. Kendi PR’ına yorumlar, mükerrer yorumlar ve kesim sonrası olaylar çıkarılır. Diğer botlar kanıtsız isim tahminiyle elenmez. Her dışlamanın sayısı ve gerekçesi tutulur.

Kimlik kanıt sırası doğrudan GitHub login, doğrulanmış commit–PR yazar ilişkisi ve gerçekten tek yazarlı olduğu kanıtlanan PR çıkarımıdır. PR açan kişi otomatik olarak PR’daki tüm commitlerin yazarı sayılmaz. Ad benzerliği tek başına eşleme kanıtı değildir. Çakışan ve çözülemeyen kayıtlar karantinaya alınır.

Kimlik eşlemelerinin kanıtı ve available_at zamanı saklanır. Tarihsel görünümde C’ye kadar bilinen eşleme kullanılır. ML kesimi t için yalnız t öncesi kanıt kullanılabilir. Hedef yorumlarındaki doğrudan loginler, t’de sabitlenen aday çiftleri etiketlemek için kullanılır; hedef dönemi yeni aday oluşturamaz.

Modüller, rapordaki gibi Java paketleri ve language-adaptors/rxjava-contrib alt projeleridir. Ana/test aynı paket modülünde birleştirilir; farklı alt projelerdeki aynı paket adı çakıştırılmaz. Alt proje önceliği ve kaynak kökleri açık kurallar dosyasına yazılır. Build ve dokümantasyon dosyaları dışlanır.

Tarihsel rapor görünümünde kanıtlı rename yolları C’deki güncel modüle normalize edilir. ML’de yalnız o kesime kadar bilinen rename kanıtı kullanılır; gelecekteki yol değişikliği geçmiş özellik hesabını değiştiremez. Aynı görünüm içinde tüm vektörler aynı modül sözlüğünü kullanır.

Bir commit aynı modülde birçok dosya değiştirse de bir katkıdır. Birçok modüle dokunursa her modülde birer katkıdır. SHA ve modül çifti tekildir. Kaynak dosya değişikliği taşıyan merge de aynı tekilleştirme kuralına tabidir. Silinen kaynak dosyası, o tarihteki kanıtlı modülüne sayılır. Dosya rename’i aynı modüle çift katkı üretmez.

Çözülemeyen katkı sayısı modül bazında raporlanır. Bilinen katkılara göre tek/sıfır kişi kalan modül, eksik kayıt varken kesin gerçek bilgi kaybı olarak sunulmaz; kapsama uyarısı taşır.

## 5 Zaman ve grafik sözleşmesi

Tüm zamanlar UTC, aralıklar başlangıç dahil ve bitiş hariçtir. Gün dahil “05.08.2015’e kadar” sınırı C=2015-08-06T00:00:00Z olarak uygulanır. Kaynak rapordaki geç yorum sayısı bu kesin sınırla tekrar kontrol edilir.

H(C), arşivin başlangıcından C öncesine kadarki tarihsel görünümdür. Sosyal metrikler, varsayılan en yüksek PageRank seçimi ve sosyal düğüm çıkarma H(C).social üzerinde çalışır. Sosyal ağ yalnız PR yorum uçlarını içerir; sırf teknik katkısı var diye sosyal ağa yeni düğüm eklenmez.

R12(C), [C−12 takvim ayı,C) teknik katkı görünümüdür. Aktif modüller, aktif katkıcılar, ayrılma öncesi commit payı ve önerideki teknik cosine bu pencereden hesaplanır. Tarihsel teknik ağ ile son 12 aylık aktif teknik görünüm ayrı etiketlenir.

F6(t), [t−6 takvim ayı,t) ML özellik görünümüdür. U6(t), bu dönemde temiz sosyal olaya katılan veya o kesimde eşlenmiş teknik katkısı olan geliştiricilerdir. Yalnız ML amaçlı sosyal grafikte U6’daki sosyal izoleler korunur; bu grafik tarihsel sosyal ağın yerine geçmez.

Arayüzün elle seçim listesi, tarihsel sosyal geliştiriciler ile aktif teknik geliştiricilerin birleşimidir. Seçilen kişi sosyal ağda yoksa sosyal durum “düğüm yok, değişiklik yok” olarak gösterilir; sosyal ağa sonradan eklenmez. Teknik katkısı yoksa teknik risk boş olabilir. Hiçbir boş sonuçta kişi gizlice değiştirilmez.

## 6 Ağ anlamları ve metrikler

Gs yönlü ve ağırlıklı DiGraph’tır. u→v, u’nun v’nin PR’larına yazdığı yorum sayısını taşır. Self-loop yoktur. Yönsüz sosyal izdüşüm Gu’da iki yönün ağırlıkları toplanır. Teknik Gt, geliştirici ve modül türlerinin ayrıldığı iki parçalı, yönsüz, ağırlıklı Graph’tır; ağırlık tekil commit-modül sayısıdır.

Zorunlu sosyal çıktılar giriş/çıkış degree centrality, betweenness, closeness, PageRank, density, yönlü zayıf bağlı bileşenler, yönsüz bağlı bileşenler ve Louvain topluluklarıdır. Giriş/çıkış yorum hacmi açıklayıcı strength sütunu olarak eklenebilir. Teknik çıktılar modül katkıcı sayısı ve geliştirici commit payıdır.

Degree centrality ağırlıksız ve n−1 paydalıdır. Betweenness yönlü, normalized=True, weight=None; closeness yönlü, içeri erişim, wf_improved=True ve distance=None kullanır. Yorum ağırlığı uzaklık yerine verilmez. PageRank alpha=0.85 ve weight="weight" kullanır. Louvain yalnız Gu’da weight="weight", resolution=1 ve seed=42 ile uygulanır.

Yönlü yoğunluk m/[n(n−1)], yönsüz yoğunluk 2m/[n(n−1)]’dir. LCC kişi sayısı ve bileşen sayısı ayrı gösterilir. n<2 yoğunluk 0’dır. Boş/kenarsız grafikte anlamlı boş değerler ve açıklamalar üretilir; kenarsız topluluklar tekil düğümlerdir. PageRank yakınsama hatası gizlenmez.

Topluluklar uzmanlık etiketi değildir. Teknik geliştirici izdüşümü, ortak modül sayısıyla yalnız ders açıklaması için üretilebilir; yeni bir tahmin modeli veya sosyal ilişki kaynağı değildir. Zorunlu ML teknik benzerlik zaten Gt’den hesaplanır.

## 7 ML hedefi ve kesin dönemler

Hedef, t öncesinde gözlenebilir tüm geçmişte hiçbir yönde PR yorum bağı olmayan u ve v’nin [t,t+6 ay) döneminde ilk kez en az bir yönde etkileşmesidir. Bu yönsüz ikili bağlantı tahminidir; sosyal kaydın yönlü yapısı korunur.

Adaylar yalnız U6(t) içindeki u<v çiftleridir. Tüm t öncesi geçmişteki mevcut bağlar dışlanır; son altı ayda görünmeyen eski bir bağ da yeni sayılmaz. Gelecekte katılan geliştiriciler kapsama alınmaz. Kayıt anahtarı cutoff,u,v’dir.

| Kullanım | Özellik başlangıcı | Kesim t | Etiket bitişi |
| --- | --- | --- | --- |
| Eğitim A | 01.01.2013 | 01.07.2013 | 01.01.2014 |
| Eğitim B | 01.07.2013 | 01.01.2014 | 01.07.2014 |
| Doğrulama | 01.01.2014 | 01.07.2014 | 01.01.2015 |
| Kilitli test | 01.07.2014 | 01.01.2015 | 01.07.2015 |

Sıralı altı özellik common_neighbors, jaccard, common_modules, technical_cosine, degree_min, degree_max’tır. İlk ikisi F6’nın yönsüz sosyal grafiğinden, teknik ikisi F6 teknik katkılarından gelir. İki geliştiricinin degree centrality değerlerinin min/max sırası yönsüz çifti simetrik tutar.

Degree için payda |U6|−1’dir. Sıfır normda cosine=0, boş komşu birleşiminde Jaccard=0; |U6|<2 ise aday yoktur. Login, gelecek aktivite, hedef dönem merkeziliği, gelecek eşleme veya tüm zamanlarla hesaplanmış katkı özelliğe giremez.

Özellik tablosu yalnız get_events_asof(clean_events,t) ile üretilir. Etiketler için ayrı ham/temiz yorum akışındaki [t,label_end) olayları kullanılır; aday kümesi ve özellikler t’de dondurulmuştur. Hedef yorumlarındaki doğrudan loginler yalnız bu sabit adayları etiketler. Etiket bitişindeki veri gelecekte yeni kimlik,modül veya aday bilgisiyle X’i yeniden kuramaz.

Model RandomForestClassifier’dır. Başlangıç parametreleri n_estimators=300, max_depth=8, min_samples_leaf=2, class_weight="balanced_subsample", random_state=42’dir. Bunlar uygulama tercihleridir; kaynak raporda doğrulanmış optimum diye sunulmaz.

Yalnız eğitimde tüm pozitifler ve en fazla pozitif sayısının beş katı negatif seed=42 ile alınır. Doğrulama ve test tam aday dağılımında kalır. Zorunlu model tek RF ayarıdır; ikinci ayar veya algoritma taraması ek teslim şartı değildir.

Doğrulamada eşik {0.1,0.2,...,0.9} içinden en yüksek F1’e göre seçilir; eşitlikte yüksek eşik kullanılır. Yöntem/eşik dondurulunca Eğitim A+B+Doğrulama ile yeniden fit edilir ve kilitli test bir kez değerlendirilir. Test kullanılarak ayar değiştirilirse yeni sonuç bağımsız test başarısı diye sunulamaz.

Zorunlu değerlendirme Precision, Recall, F1, confusion matrix ve sınıf sayılarıdır. AP ve Jaccard baseline yalnız açıklayıcı yardımcı sonuç olabilir; P@3/R@3 ve ek model deneyleri zorunlu değildir. Yüksek skor teslim garantisi değildir; doğru RF deneyi ve sınırlarının açıklanması zorunludur.

İki sınıf oluşmuyorsa RF eğitilemez; bu bir tamamlanma engelidir. Düşük örnek sayısı saklanmaz. Kural tabanlı veya sahte skor geliştirmede kullanılabilir, fakat nihai RF tesliminin yerine geçemez. Veri yetersizse önce temizleme ve aday kuralları doğrulanır; gerekçeli kapsam kararı olmadan dönem veya depo değiştirilmez.

## 8 Model kullanımı ve dönemlerin ayrılması

evaluation_model kilitli test sonucunu üreten ve değişmeden saklanan modeldir. Aynı eğitimli RF, C’deki F6 özelliklerine uygulanabilir; zorunlu ikinci operational_model yoktur. Test satırlarını eğitimde yeniden kullanmak bu sürümün zorunlu akışına dahil değildir.

C’deki öneriler için gelecek altı aylık tam etiket yoktur. Dolayısıyla bu öneriler doğrulanmış gelecek sonuç değil model skorudur. RF çıktısı kalibre edilmemiş olasılık tahmini/model skoru olarak adlandırılır; yüzde kesin iş birliği olasılığı veya kanıtlanmış risk azalması denmez.

PairScore yalnız daha önce hiç sosyal bağı olmayan ve güncel U6 içinde kalan çiftlere verilir. Mevcut bağlar için RF çağrılmaz. predict_proba pozitif sütunu model.classes_ üzerinden çözülür. Model eksik, özellik sürümü uyumsuz veya çift kapsam dışıysa score=null ve açıklamalı durum döner.

Model kartı veri kaynağını, eğitim/etiket dönemlerini, özellik sırasını, sınıf/örnekleme sayılarını, eşiği, seed ve paket sürümlerini taşır. Değerlendirme kesimi ile C’deki çıkarım kesimi ayrı alanlardır; aynı tarih olmaları istenmez.

## 9 Ayrılma riski ve rapora uygun sıralama

k(d,m), R12 içindeki d’nin m’ye dokunan tekil commit sayısıdır. K(m), aynı penceredeki tüm eşlenmiş geliştiricilerin modüle katkı toplamıdır. D(m), en az bir katkısı olan geliştirici kümesidir. Yalnız k(d,m)>0 modüller d’den etkilenmiştir.

a_before=|D(m)|, a_after=|D(m) çıkar d| ve R(d,m)=k(d,m)/K(m) hesaplanır. Etkilenen, son 12 ayda aktif ve a_after≤1 olan modüller kırılgandır. R paydası ayrılma öncesi toplamdır. Commit, bilgi/sorumluluğun yaklaşık göstergesidir.

Modüller R azalan sırayla işlenir. Eşit R’de a_after artan, ardından K azalan ve module_id artan kullanılır. Sıfır alternatif katkıcılı modül, daha yüksek R’li tek alternatif katkıcılı modülün önüne otomatik geçmez. Bu kural rapordaki commit payı önceliğini korur.

Sosyal simülasyonda d tarihsel Gs’den çıkarılır; kalan izoleler korunur. Önce/sonra düğüm, kenar, zayıf bileşen, LCC ve density ölçülür. Yoğunluk artışı kendiliğinden dayanıklılık artışı değildir.

Teknik simülasyonda aktif Gt’den d çıkarılır, modül düğümleri korunur. Sıfır ve tek aktif katkıcılı modül toplamı ile d’den etkilenenlerin sayıları ayrı verilir. Zaten kırılgan olanlar ile yeni kırılganlaşanlar ayrılır. Truck Factor=1 kaynakta verilen depo referansıdır; bu modül ölçütüyle yeniden hesaplanmış değildir.

## 10 Önleyici öneri ve açıklama

Aday c, d’den farklı, R12’de en az bir eşlenmiş teknik katkısı bulunan ve hedef m’de R12 içinde katkısı olmayan geliştiricidir. Bot/ghost ve aynı listede önceden seçilmiş aday elenir. Geçmişte fakat aktif dönemden önce m’ye katkı vermiş kişi aktif katkıcı sayılmaz; bu geçmiş deneyim açıklamada gösterilebilir.

Sosyal yakınlık için mevcut bağ H(C).social’ın yönsüz toplam ağırlığı w üzerinden S=w/(w+5) olarak hesaplanır. Tarihsel bağ bulunduğunda yalnız son altı ay sessiz diye S sıfırlanmaz ve RF çağrılmaz. Hiç bağ yok ve çift F6 kapsamındaysa S=RF skoru; kapsam dışındaysa S=0 ve gerekçe kullanılır.

Teknik yakınlık T, d ile c’nin R12 commit-modül vektörlerinin cosine benzerliğidir. Ortak cosine yardımcısının sahibi Kişi 2’dir; Kişi 3 bunu F6 özelliklerinde, Kişi 5 öneri motorunda R12 vektörleriyle kullanır. Pencereyi çağıran rol seçer. Kişi 4 risk tablosunu sağlar, aday puanını hesaplamaz.

S=T=0 aday destek yokluğu nedeniyle elenir. Tasarım puanı score=0.50S+0.30T+0.20R’dir. Katsayılar uygulama kararıdır, eğitilmiş optimum değildir. Aynı hedef modülde R sabit olduğu için adayların kendi aralarındaki sırasını değiştirmez; modüller arası öncelik ayrıca R sırasıyla uygulanır.

Risk sırasındaki her modülde en yüksek score ve eşitlikte en küçük candidate_id seçilir. Her modüle en fazla bir ve her adaya en fazla bir öneri verilir; üç öneride durulur. Aday yoksa açıklama verilip sonraki modüle geçilir. 0–3 öneri normaldir; aynı kişiyle liste doldurulmaz. Greedy yöntem global optimum iddia etmez.

Her öneri d,c,m, kalan katkıcı sayısı, commit payı, S/T/R, toplam puan, sosyal dayanak, kullanılan pencereler ve gerekçeyi gösterir. Sosyal dayanak existing, new_predicted veya technical_only olur. Skor d henüz projedeyken hesaplanır; d silinmiş grafikten öneri skoru çıkarılmaz.

Varsayımsal etki için adayın yeterli eğitimle bağımsız katkı sağlayabildiği varsayılır ve yalnız a_potential=a_after+1 gösterilir. Gerçek commitler ve paylar değiştirilmez. 0→1 hâlâ kırılgan, 1→2 bu katkıcı sayısı eşiğinde kırılganlık dışıdır. Sosyal kenar eklemek bilgi aktarımı kanıtı sayılmaz.

Model yokken risk ekranı kullanılabilir; öneri bölümü RF gerektiren teslimin tamamlanmadığını gösterir. Sahte sağlayıcı açıkça etiketli geliştirme fixture’ı dışında gerçek sonuç gibi kullanılamaz.

## 11 Veri tipleri ve dosya sözleşmesi

Kimlikler string, tarihler UTC ISO 8601, sayımlar negatif olmayan integer, kenar ağırlıkları pozitif integer, skorlar sonlu float’tır. Kimlikler dev:login ve module:anahtar biçimindedir. Login küçük harfe çevrilir; gösterim adı ayrı kalır. JSON’da bilinmeyen değer null, gerçek sıfır 0’dır; NaN/Infinity yazılmaz.

Kişi 1’in iç ara verisi raw_comments ve raw_commit_files kayıtlarını korur. Yorumda event_id,pr_id,raw_commenter_key,raw_author_key,created_at,comment_kind; dosya olayında commit_sha,raw_author_key,raw_path,committed_at,change_type,previous_path bulunur. previous_path yalnız rename yoksa null olabilir. Bunlar yeni veri toplama değil ham arşivin denetlenebilir dönüşümüdür.

identity_map alanları raw_author_key,developer_id,evidence_type,evidence_id,available_at,status; module_map alanları raw_path,module_id,rule_id,valid_from,valid_to,evidence_id’dir. Kimlik belirsizliği ve modül kalite bilgisi quality_report’a bağlanır.

get_events_asof(clean_events,cutoff), Kişi 1’in tek as-of birleştirme yüzeyidir. Kişi 1 geçmişte bilinen kimlikleri ve sosyal olayları çözer; teknik modül dönüşümü için Kişi 2’nin resolve_technical_events fonksiyonunu çağırır. Dönen katkı, modül haritası ve kaliteyi AsOfEventBundle içinde birleştirir. Kişi 1 teknik kuralları yeniden yazmaz. Fixture’da aynı sözleşmeli teknik sağlayıcı kullanılabilir; gerçek entegrasyonda Kişi 2’nin uygulaması bağlanır.

Dışa verilen developers.csv alanları developer_id,login,display_name,first_seen_at; comments.csv alanları event_id,pr_id,commenter_id,author_id,created_at,comment_kind; contributions.csv alanları commit_sha,developer_id,module_id,committed_at,has_main,has_test’tir. Commit-modül tekildir. schema_version ve pencere bilgisi yan manifestte bulunur.

Ham ad/e-posta arayüzde ve genel indirmelerde gösterilmez. İç kimlik kanıtları erişimi sınırlı yerel dosyada kalır. Kayıp kayıtlar quarantine’a neden koduyla gider; eksik veri gerçek sıfır gibi sunulmaz.

## 12 Fonksiyonlar ve ortak nesneler

Ortak Python tipleri contracts/types.py dosyasında tanımlanır. Kişi 2 bu dosyanın ve paket klasörlerinin yalnız başlangıç iskeletini açar; tiplerin alan/içerik sahibi Kişi 1’dir. Ortak fonksiyon imzalarının koordinatörü Kişi 5’tir. Başlangıç dosyası oluşturmak o dosyanın uygulama sahipliğini devretmez. data/raw_io.py, identity.py, social.py ve asof.py Kişi 1; data/technical.py, config/modules ve graphs Kişi 2; ml Kişi 3; analysis, visuals ve risk ayrılma kodu Kişi 4; recommendations, ui, app.py ve pipeline uygulaması Kişi 5’tir. technical.py kimlik/as-of katmanını geri çağırmaz.

Kişi 1: load_events(config) → CleanEventBundle; get_events_asof(clean_events,cutoff) → AsOfEventBundle. Raw JSON’u tek kez okur, kimlik kanıtlarını ve sosyal temizliği yürütür. Teknik yardımcıyı çağırıp sonucu birleştirir. Teknik modül eşleme algoritması bu rolün değildir.

Kişi 2: resolve_technical_events(raw_commit_files,identity_snapshot,cutoff,module_rules) → TechnicalEventBundle; build_snapshot(asof_events,start,end,purpose) → GraphSnapshot; cosine_similarity(vector_a,vector_b) → float. TechnicalEventBundle contributions,module_map,quality,metadata taşır. Yardımcı yalnız cutoff öncesi kanıtı kullanır, ağ isteği yapmaz ve Kişi 1’i geri çağırmaz. purpose historical,technical_active,ml olabilir.

GraphSnapshot metadata,social_nodes,social_edges,technical_developers,modules,technical_edges alanlarını taşır. As-of kesimi, alt pencere başlangıcından ayrıdır. ML görünümünde U6 korunur; tarihsel sosyal düğüm evreni değiştirilmez. Kenarlar src,dst,weight veya developer_id,module_id,weight alanlarına sahiptir.

Kişi 3: build_temporal_dataset(clean_events,split_spec) → TemporalDataset; train_and_evaluate(dataset,config) → ModelBundle; score_pairs(context,pairs,model) → PairScore listesi. Bu rol her split için Kişi 1’in get_events_asof ve Kişi 2’nin build_snapshot fonksiyonlarını çağırır.

Kişi 5: build_analysis_context(clean_events,cutoff,model_info) → AnalysisContext ve assemble_analysis(config) → AnalysisBundle. AnalysisContext historical_snapshot,technical_active_snapshot,ml_snapshot,history_social_pairs,quality,metadata,model_info alanlarını taşır. historical_snapshot=H(C), technical_active_snapshot=R12(C), ml_snapshot=F6(C)’dir.

Kişi 4: compute_metrics(snapshot) → MetricsBundle; render_networks(snapshot,metrics,output_dir) → VisualBundle; simulate_removal(context,developer_id) → RemovalResult. Kişi 5: recommend(context,removal,score_provider,limit=3) → Recommendation listesi. VisualBundle, grafik türü/penceresi ve açıklamasıyla yerel PNG/SVG görsellerini taşır; PyVis isteğe bağlıdır. score_provider çift listesini Kişi 3’ün skorlarına bağlayan Kişi 5 adaptörüdür.

PairScore alanları u,v,score,score_type,eligible,reason,model_id,feature_cutoff’tur. RemovalResult developer_id,before,after,affected_modules,preexisting_fragile,coverage_warnings taşır. Recommendation rank,developer_id,candidate_id,module_id,S,T,R,score,social_basis,reason,potential_after taşır.

AnalysisBundle metadata,quality,historical_metrics,removal,recommendations,model_card,evaluation taşır. evaluation kendi geçmiş test dönemini saklar; kullanıcı senaryosunun C tarihiyle aynı olma şartı yoktur. İnference verisi C’yi aşamaz ve modelin eğitim etiketleri C’den ileri olamaz.

Bu sürümün veri sözleşmesi schema_version=3’tür; belge sürümü 1.3’den ayrıdır. ModelBundle model,model_id,feature_columns,feature_schema_version,model_card,evaluation,artifact_paths taşır. PairScore.score_type rf_uncalibrated veya unavailable; geçerli score [0,1], geçersiz score null’dır. CleanEventBundle metadata,raw_comments,raw_commit_files,identity_map,module_rules,quality; AsOfEventBundle metadata,developers,comments,contributions,module_map,quality taşır. Kanonik teknik tablolar Kişi 2’nin yardımcısında, birleşik çıktı Kişi 1’in get_events_asof fonksiyonunda oluşur.

Tüm sonuçlarda schema_version,run_id,source_manifest_hash,config_hash,analysis_cutoff,purpose,status,warnings bulunur. Birden fazla pencere varsa her alt sonuç kendi window_start/window_end alanını taşır. Modelin eğitim tarihleri ve özellik sürümü ayrıca doğrulanır; değerlendirme metrikleri kullanıcı seçimiyle yeniden eğitilmez.

status ok,partial,unsupported,error olabilir. error_code INVALID_INPUT,SCHEMA_MISMATCH,MISSING_DATA,INCOMPLETE_HORIZON,IDENTITY_CONFLICT,MODEL_UNAVAILABLE,METRIC_FAILURE değerlerinden biridir. Aday/risk yokluğu ok ve boş listedir. Beklenmedik veri kusuru açıklamalı hata veya partial üretir; kapsam bileşeni desteklenmiyorsa nihai kabul geçmez.

## 13 Arayüz ve çalıştırma

Streamlit, kaynak/kalite durumu, tarihsel sosyal ve teknik ağlar, merkezilik/topluluk, geliştirici seçimi, ayrılma önce/sonra, modül riski, öneriler ve RF değerlendirmesini gösterir. Bunlar ayrı uygulamalar değil tek arayüzün görünümleridir.

Varsayılan kişi tarihsel sosyal PageRank’te en yüksek olan, eşitlikte en küçük developer_id’dir. Betweenness veya elle seçim desteklenir. Gerçek veri, sentetik fixture, eksik model ve veri kapsaması görünürdür. Hiçbir durumda sessizce sahte sonuç gösterilmez.

Tüm görünümler ortak C kesimini kullanır; sosyal H, teknik R12 ve özellik F6 pencereleri ekranda ayrı yazılır. Ekrandaki eski kişinin sonuçları yeni kişi altında kalmaz. Filtreli görsel tam ağ metriği yerine geçmez.

Matplotlib veya PyVis rapordaki araç tercihidir; animasyon zorunlu değildir. Kişi 4 yön, ağırlık, düğüm türü ve topluluk lejantlarıyla hazır ağ görsellerini üretir; Kişi 5 bunları basit Streamlit görünümlerine yerleştirir. Sayısal sonuçlar tabloda da gösterilir. JSON/CSV indirme run_id, dönemler ve gerçek/varsayımsal ayrımını korur.

Python 3.12 hedeflenir. GitHub repo iskeleti, pyproject.toml başlangıcı, .gitignore, README başlangıcı ve ilk ortam/lock düzeni Kişi 2’nin sorumluluğudur. Her rol ihtiyaç duyduğu paketleri bildirir; Kişi 2 birlikte çalışan sürümleri G0’da kilitleyip ilk kurulum PR’ında toplar. Sonraki bağımlılık değişiklikleri ilgili rol tarafından testli PR ile yapılır. Kişi 5 uygulamanın çalıştırma komutlarını ve entegrasyon uyumunu sağlar. PyVis isteğe bağlıdır; UI yeniden çizimi eğitim başlatmaz.

config/default.json zorunlu anahtarları schema_version=3,raw_data_path,artifact_dir,analysis_cutoff,risk_months=12,feature_months=6,seed=42,max_recommendations=3,bot_rules_path,identity_rules_path,module_rules_path,model_path ve splits_path’tir. Skor ağırlıkları 0.50/0.30/0.20 olarak ayrıca sürümlenir. splits.json bölüm 7’deki tarihleri içerir. Konfigürasyon değişirse config_hash değişir.

Çalıştırma yüzeyi python -m devrescue.pipeline --config config/default.json ve streamlit run app.py olur. README veri konumu, temizleme, eğitim/değerlendirme ve uygulama açılışını anlatır; kişisel mutlak bilgisayar yolları koda gömülmez. Çalışma süreleri ölçülür; önceki 1.0 belgedeki kanıtsız 5 dakika/3 saniye hedefleri zorunlu kabul şartı değildir.

## 14 Paralel çalışma ve göreli takvim

G0 iş günü 1: Kişi 2 önce GitHub repo/dosya iskeletini ve temel ortamı hazırlar; herkes aynı başlangıç commit’inden kendi feature dalını açar. Kişi 1 ortak tip içeriği, ham/sosyal olay ve kimlik örneğini; Kişi 2 teknik dönüşüm ve grafik fixture’ını; Kişi 3 sahte PairScore’u; Kişi 4 metrik, görsel ve RemovalResult örneğini; Kişi 5 öneri örneği ve UI iskeletinin uygulama içeriğini üretir.

G1 iş günü 3: gerçek veri profilinde yöntem engeli kontrol edilir; her rol fixture üzerinde çalışır. Kişi 3 aday ve sınıf yeterliliğini denetler. Kilitli testteki başarı metrikleri bu aşamada ayar seçmek için açılmaz.

G2 iş günü 6: gerçek AsOfEventBundle, grafikler, eğitim/doğrulama tablosu, risk ve UI adaptörleri birleşir. G3 iş günü 9: yöntem dondurulur, tek RF test sonucu üretilir ve gerçek öneriler bağlanır. G4 iş günü 11–12: temiz kurulum, tümleşik kabul, rapor ve sunum provası tamamlanır.

Bu tarihler başlangıca göre tahmindir; dersin kesin teslim tarihi verilmediği için takvim tarihi uydurulmaz. Yetişmezse ek görsellik ve yardımcı analizler azaltılır; RF, zaman ayrımı, zorunlu metrikler ve rapor gereksinimleri çıkarılmaz.

Başlangıç repo teslimi bir defalıktır: Kişi 2 .github içindeki PR şablonu/CODEOWNERS gibi iş birliği dosyalarını gerekiyorsa, src/devrescue ve alt paketlerini, tests/fixtures, config, contracts ve docs klasörlerini; __init__.py, app.py ve pipeline.py başlangıçlarını hazırlar. Boş klasörler Git’te izlenmediği için gerekli yerlere açıklayıcı README veya .gitkeep eklenir. Ham veri, .venv, gizli anahtarlar, cache ve üretilmiş büyük dosyalar .gitignore ile dışlanır. Zorunlu yeni CI veya dağıtım sistemi eklenmez. İlk PR birleşince app.py/pipeline.py uygulaması ve README’nin çalıştırma bölümü Kişi 5’e, alan kodları kendi sahiplerine geçer. Analiz bağımlılığı temiz olaylar → grafik/ML → risk/öneri → UI olarak kalır. Ortak imzalar Kişi 5 koordinasyonunda güncellenir.

## 15 Kabul testleri ve kaynak eşleşmesi

KAB01 veri: ham/sosyal temizlik, bot/ghost, self-loop, tekrar yorum, kimlik çakışması ve UTC sınırı Kişi 1’e; çok dosyalı commit, modül/alt proje, rename ve teknik tekilleştirme Kişi 2’ye aittir. Karşılıklı inceleme ve tek kalite raporu yapılır. Hiçbiri diğerinin dönüşümünü yeniden yazmaz.

KAB02 ağ: A→B iki ve B→A üç yorum Gu’da weight=5 verir; ortak teknik modül sosyal bağ üretmez. Grafik/düğüm evreni/cosine testleri Kişi 2’ye, elle hesaplanan merkezilik, topluluk ve görsel lejant testleri Kişi 4’e aittir. Kişi 3 grafik kurucuyu, Kişi 5 metrik/görsel sonuçlarını inceler.

KAB03 ML: gelecek olay/kimlik/rename kanıtı geçmiş X ve adayları değiştirmez; t’deki olay geçmişe girmez; eski bağ aday değildir; iki yön aynı etikettir; negatif örnekleme yalnız train’dedir; test y seçilen yöntemi/eşiği değiştirmez. Sahip 3, inceleyen 4.

KAB04 risk: M1 yalnız A,M2 A+B,M3 B+C iken A çıkarılınca 0,1,2 alternatif kalır; M3 etkilenmiş değildir. A=8,B=2 katkıda R=0.8 kalır. R=0.9 ve a_after=1 modül, R=0.8 ve a_after=0 modülden önce gelir. Sahip 4, inceleyen 5.

KAB05 öneri: mevcut tarihsel bağ RF’ye gitmez; son altı ay sessizlik eski bağı yok etmez; aktif modül katkıcısı aday değildir; aday/modül tekrarlanmaz; S=T=0 elenir; 0–3 sonuç normaldir. Potansiyel 0→1 hâlâ kırılgan, 1→2 eşik dışıdır. d silinmeden puan hesaplanır. Uygulayan Kişi 5, bağımsız doğrulayan Kişi 4’tür.

KAB06 UI: kişi ve C değişiminde eski sonuç kalmaz; C ortak olsa da H/R12/F6 farklı pencere etiketlerini korur; model yokken sahte başarı yoktur; indirmede dönem/provenans korunur. Sahip 5, inceleyen 1.

KAB07 bütünleşme: get_events_asof → build_snapshot → AnalysisContext → simulate_removal/score_pairs/recommend → AnalysisBundle → UI akışı gerçek veriyle geçer. Her modülün hatasını kendi sahibi düzeltir. Boş grafik,teknik katkısız kişi,aday yok,model yok ve bozuk giriş ayrıca denenir.

KAB08 teslim: temiz kurulumdan sonra kaynak veriden aynı olaylar,metrikler,model ve aday sırası yeniden üretilir; seed/sürümler kaydedilir. Eğitimli RF ve Precision/Recall/F1 raporu yoksa proje tamamlandı kabul edilmez. Gerçek bilgi aktarımı kanıtlanmış gibi yazılmaz.

Kaynak rapor bölüm 1, kapsam ve ürün akışıyla; bölüm 2, veri/temizlik kurallarıyla; bölüm 3, grafik ve zaman tanımıyla; bölüm 4, iki ağın yön/ağırlık/düğüm türü açıklayan şemasıyla; bölüm 5, RF ve önleyici öneriyle; bölüm 6, metrikler ve araçlarla karşılanır.

Şemada en az dört geliştirici ve iki modül bulunur. Kişi 2 düğüm/kenar veri doğruluğunu, Kişi 4 ağ şemasını ve görsellerini, Kişi 5 önerilen iş birliği örneğini ve arayüze yerleştirmeyi sağlar. Sosyal ok, teknik iki parçalı bağ ve öneri ayrı lejantla gösterilir.

Raporun ham/sosyal veri ve kimlik bölümünü Kişi 1; teknik modül dönüşümü ve topolojiyi Kişi 2; ML deneyini Kişi 3; sosyal metrikler, topluluklar, görseller ve ayrılma riskini Kişi 4; öneri motoru, kullanım ve çalıştırmayı Kişi 5 yazar. Herkes kendi yöntemini, testini ve sınırını teslim eder. Kişi 5 yalnız biçim birleşimini koordine eder.

## 16 Sürüm değişiklikleri ve doğrulama sınırı

1.1’deki kapsam ve yöntem düzeltmeleri ile 1.2’deki ana teknik görev dengesi korunmuştur. 1.3’te yalnız GitHub repo başlangıcı, temel kurulum dosyaları ve ilk ortam/lock düzeni Kişi 5’ten Kişi 2’ye aktarılmıştır. Kişi 5 öneri motoru, uygulama entegrasyonu ve çalıştırma içeriğinin sahibi olarak kalır. Veri sözleşmesi schema_version=3’tür; bu sahiplik değişikliği yeni şema gerektirmez.

Bu sürüm içerik, kapsam, roller, zamanlar, formüller, fonksiyon imzaları ve kabul maddeleri açısından kaynak raporla karşılaştırılmıştır. Ham veri yeniden işlenmiş, gerçek model eğitilmiş veya yazılım testleri çalıştırılmış değildir. Bunlar proje uygulamasının KAB01–KAB08 kanıtlarıdır; PRD’nin eksiksizliği bu deneylerin başarı garantisi değildir.

Veri kaynağı: SNet arşivi, https://zenodo.org/records/15223467 ve DOI 10.5281/zenodo.15223467. Depo geneli Truck Factor ile modül bazlı kırılganlık birbirinden ayrı raporlanır.


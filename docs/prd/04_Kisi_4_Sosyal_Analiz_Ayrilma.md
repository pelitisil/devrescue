> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1Ch7QZLTi1nN-04Mx3NRiSLC-vQYxn_Zy4vDGJ_oxBJA/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Kişi 4 Sosyal Analiz ve Ayrılma PRD

Elif Nur Aydın için önerilen rol | Sürüm 1.3 | 1 Aralık 2026

Bu belge kaynak proje raporuna ve Ortak PRD 1.3’ye bağlıdır. Bu rol sosyal ağ metriklerini, toplulukları, hazır ağ görsellerini ve seçilen kişinin ayrılma riskini üretir. Aday seçme ve öneri puanlama Kişi 5’in tek sorumluluğudur; kaynak rapordaki risk tanımı korunur.

## 1 Sahiplik ve iş yükü

src/devrescue/analysis, src/devrescue/visuals ve src/devrescue/risk içindeki ayrılma hesapları bu role aittir. compute_metrics, render_networks, simulate_removal ve RemovalResult üretilir. Öneri aday filtreleri, recommend ve Recommendation Kişi 5’e aktarılmıştır; RF Kişi 3’tedir.

| Paket | İş | Puan |
| --- | --- | --- |
| R1 | Sosyal merkezilik ve ağ özetleri | 6 |
| R2 | Louvain şema ve hazır ağ görselleri | 5 |
| R3 | Ayrılma simülasyonu ve modül riski | 6 |
| R4 | Sınır testleri ve varsayımsal etki kontrolü | 4 |
| R5 | Rapor ML ve öneri incelemesi | 3 |

Toplam 24 göreli puandır. Öneri motoru bu rolden çıkarılmış, yerine NetworkX tabanlı sosyal metrikler/topluluklar ve hazır ağ görselleri eklenmiştir. Görselleri Kişi 5 tekrar üretmez. Yeni algoritma veya rapor kapsamı eklenmez.

## 2 Kesin giriş ve fonksiyonlar

compute_metrics(snapshot) → MetricsBundle; render_networks(snapshot,metrics,output_dir) → VisualBundle; simulate_removal(context,developer_id) → RemovalResult uygulanır. recommend ve aday puanlama bu rolün fonksiyonu değildir. Sosyal metrikler H(C).social üzerinde, teknik risk R12 üzerinde çalışır.

context.historical_snapshot sosyal önce/sonra analizi,context.technical_active_snapshot son 12 aylık risk,context.ml_snapshot ve history_social_pairs RF uygunluğu içindir. Bağlamı Kişi 5,bu görünümleri Kişi 2 üretir.

Kişi 4’ün çıktıları MetricsBundle, hazır PNG/SVG ağ görselleri ve RemovalResult’tır. Gs’de giriş/çıkış derece, yönlü ağırlıksız betweenness, içeri closeness ve ağırlıklı PageRank; Gu’da Louvain; ayrıca density, bileşen ve LCC hesaplanır. Ortak PRD parametreleri aynen kullanılır.

## 3 Ayrılma ve modül sırası

Sosyal d,H(C).social’dan kopya üzerinde çıkarılır; kalan izoleler tutulur. Düğüm/kenar,bileşen,LCC ve density önce/sonra gösterilir. d sosyal ağda yoksa değişiklik yok durumu döner; yapay düğüm eklenmez.

Teknik risk R12’de hesaplanır. Yalnız d’nin aktif katkısı olan modüller etkilenmiştir. a_before,a_after ve R=k(d,m)/K(m) ayrılma öncesi sayımlardan hesaplanır. a_after≤1 etkilenen modüller kırılgandır.

Birinci sıralama R azalan; yalnız eşit R’de a_after artan,K azalan,module_id artandır. Örneğin R=0.9,a_after=1 modül,R=0.8,a_after=0 modülden önce gelir. Bu kural bütün çıktılarda aynıdır.

Sıfır/tek aktif katkıcılı modül toplamı,yeni kırılganlaşanlar ve zaten kırılgan olanlar ayrı gösterilir. d’nin etkilemediği modüller yeni ayrılma riski diye sayılmaz. Eşlenemeyen katkılar kapsama uyarısıdır. Truck Factor kaynak referansıdır.

## 4 Sosyal metrikler ve ağ görselleri

compute_metrics için degree ağırlıksızdır; betweenness normalized=True ve weight=None; closeness wf_improved=True ve distance=None; PageRank alpha=0.85 ve weight=weight’tir. Yorum sayısı uzaklık olarak verilmez.

Louvain yalnız Gu’da weight=weight, resolution=1 ve seed=42 ile uygulanır. Topluluk kimlikleri deterministik sıralanır. Topluluklar uzmanlık veya departman etiketi değildir.

render_networks sosyal yönlü ağ, teknik iki parçalı ağ ve temsilî şemayı üretir. Yön okları, ağırlık, geliştirici/modül türü ve topluluk lejantı okunur olmalıdır. Yerleşim seed=42 ile tekrar üretilebilir. PyVis zorunlu değildir; statik görsel yeterlidir.

Görsel alt ağ filtreleri tam ağ metriklerini değiştirmez. VisualBundle görsel yolu/türü, dönem ve lejant açıklamasını taşır. Kişi 5 hazır görseli arayüze yerleştirir; çizim algoritmasını tekrar yazmaz.

Öneri motoruna R sırasındaki affected_modules, a_after, commit payları ve kapsama uyarıları RemovalResult olarak verilir. Kişi 4 aday seçmez ve S/T/score hesaplamaz; Kişi 5’in önerilerini KAB05 kapsamında bağımsız kontrol eder.

## 5 Varsayımsal etki ve testler

a_potential=a_after+1 hesabını aday seçimi tamamlandıktan sonra Kişi 5’in öneri motoru üretir. Kişi 4 bağımsız testte 0→1’in hâlâ kırılgan, 1→2’nin yalnız katkıcı sayısı eşiğinde kırılganlık dışı olduğunu doğrular. Gerçek commit ve payların değişmediğini kontrol eder; bilgi aktarımı kanıtı iddia edilmez.

KAB02’nin metrik/görsel tarafında küçük zincirde derece, betweenness, closeness ve yön elle doğrulanır; boş/kenarsız ağ, deterministik topluluk ve lejant test edilir. KAB04’te M1=A,M2=A+B,M3=B+C örneği, R=8/10 ve R önceliği karşı örneği kullanılır. KAB05’te Kişi 5’in filtre/sıralama testleri bağımsız incelenir.

Aynı bağlamla ikinci simülasyon ilkinden etkilenmemeli; sosyal izoleler korunmalı; teknik katkısız kişide boş risk normal olmalıdır. Model eksikliği gerçek finalde sahte skorla örtülmemelidir.

## 6 Teslim ve bağımlılık

MetricsBundle, metrics/communities tabloları, VisualBundle ve hazır ağ şemaları, RemovalResult JSON/CSV, modül risk tablosu ve sosyal analiz/ayrılma yöntem metni teslim edilir. Recommendation ve puan gerekçelerini Kişi 5 üretir.

G0 metrik, görsel ve RemovalResult fixture’ı; G1 küçük grafikte hesap/çizim/risk testleri; G2 gerçek H ve R12 analizi; G3 Kişi 5’e hazır veri/görsel teslimi ve bağımsız öneri kontrolü; G4 boş sonuç ve varsayımsal etki provası tamamlanır.

Bağımsız inceleme görevi Kişi 3’ün zaman ayrımı/model kartı ve Kişi 5’in öneri kurallarıdır; bu rolün metrik/risk/görsellerini Kişi 5 inceler. Doğru sosyal metrikler, topluluklar, okunur ağ görselleri ve R sıralı ayrılma hesabı tamamlandığında rol bitmiş sayılır.


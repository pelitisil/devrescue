> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1SUiN2Doz6IKv5zq6hy45aKMR25Y-m6PtPxQeWf4Bpto/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Kişi 5 Öneri ve Arayüz PRD

Ömer Faruk Bakırcı için önerilen rol | Sürüm 1.3 | 1 Aralık 2026

Bu belge kaynak proje raporuna ve Ortak PRD 1.3’ye bağlıdır. Bu rol sabit kurallı öneri motorunu uygular, hazır analiz/görselleri Streamlit’e bağlar ve çalıştırılabilir teslimi koordine eder. Veri, ML, metrik, çizim ve ayrılma hesaplarını yeniden yazmaz.

## 1 Sahiplik ve iş yükü

src/devrescue/recommendations, src/devrescue/ui, recommend, Recommendation, app.py uygulama içeriği, pipeline orkestrasyonu, build_analysis_context ve assemble_analysis bu role aittir. GitHub repo/dosya iskeleti, pyproject.toml/.gitignore/README başlangıcı ve ilk ortam/lock düzeni Kişi 2’ye aktarılmıştır. Bu rol ilk teslimden sonra uygulama girişlerini ve README’nin gerçek çalıştırma bölümünü geliştirir. Ağ görselleri Kişi 4’ten hazır alınır.

| Paket | İş | Puan |
| --- | --- | --- |
| U1 | Aday filtreleri ve öneri puanlama | 6 |
| U2 | Basit Streamlit akışı ve hazır görsel sunumu | 5 |
| U3 | Analiz bağlamı ve pipeline uygulaması | 3 |
| U4 | Cache indirme ve hata durumları | 3 |
| U5 | Test README yöntem ve entegrasyon | 5 |

Toplam 22 göreli puandır: önceki 24 puandan bir defalık repo/ortam başlangıcı için 2 puan Kişi 2’ye aktarılmıştır. Öneri motoru mevcut sabit formül ve filtreleri uygular; yeni model geliştirilmez. UI basit seçim, tablo ve hazır görselle sınırlıdır; özel animasyon veya ikinci görselleştirme motoru yapılmaz.

## 2 Kesin bağlam ve entegrasyon yüzeyi

build_analysis_context(clean_events,cutoff,model_info) → AnalysisContext; assemble_analysis(config) → AnalysisBundle uygulanır.

Kişi 1’in get_events_asof fonksiyonu ve Kişi 2’nin build_snapshot fonksiyonu çağrılarak historical_snapshot=H(C),technical_active_snapshot=R12(C),ml_snapshot=F6(C) hazırlanır. history_social_pairs H’nin tüm gözlenebilir yönsüz çiftleridir. Kimlik eşleme ve grafik hesabı burada yeniden yazılmaz.

Kişi 4’ün simulate_removal(context,d) çıktısı bu rolün recommend(context,removal,score_provider,limit=3) fonksiyonuna verilir. score_provider, Kişi 3’ün score_pairs(context,pairs,model) fonksiyonuna bağlanan adaptördür. Kişi 5 modeli veya ayrılma hesabını yeniden yazmaz.

Öneri motoru: aday d’den farklı, R12’de teknik katkısı olan ve hedef modülde aktif katkısı olmayan kişidir. Mevcut tarihsel sosyal bağda S=w/(w+5), yeni ve U6 içindeki bağda S=RF skoru, kapsam dışında S=0 kullanılır. T, Kişi 2’nin cosine yardımcısıyla R12 vektörlerinden gelir. S=T=0 elenir. score=0.50S+0.30T+0.20R hesaplanır. RemovalResult’ın R sırasındaki her modülde en yüksek skor ve eşitlikte candidate_id seçilir. Bir aday/bir modül en fazla bir kez, toplam en fazla üç öneri alır. Skorlar d çıkarılmadan önce hesaplanır. AnalysisBundle; H metriklerini, ayrılmayı, önerileri ve kendi geçmiş dönemli RF değerlendirmesini ayrı taşır.

G0’da açıkça etiketli fixture ile ekran akışı kurulur. Gerçek veri modu dosya/model eksikliğinde sessizce sentetiğe geçmez.

## 3 Zorunlu ekran davranışları

Veri durumu kaynak,C,manifest,temizleme sayıları ve kimlik kapsamasını gösterir. Kaynak raporun referans sayısı ile bu çalıştırmanın sayısı ayrılır; ham ad/e-posta gösterilmez.

Ağ ekranı Kişi 4’ün VisualBundle içindeki hazır sosyal/teknik görsellerini kullanır. Son 12 aylık teknik risk tablosu ayrı dönem etiketi taşır. Kişi 5 NetworkX çizim veya merkezilik algoritmasını yeniden yazmaz; yalnız kullanıcı seçimi ve sonuç sunumunu bağlar.

Varsayılan kişi tarihsel sosyal ağın en yüksek PageRank kişisidir. Betweenness veya elle seçim vardır. Elle liste tarihsel sosyal ve aktif teknik geliştiricilerin birleşimidir; sosyal ağda olmayan teknik katkıcı grafiğe eklenmez.

Ayrılma ekranı sosyal önce/sonra,bileşen,LCC,density ve teknik aktif modül riskini gösterir. Commit payına göre R azalan sıralama korunur; kalan katkıcı sayısına göre gizlice yeniden sıralanmaz.

Öneriler en fazla üçtür; aday,modül,S/T/R,score,dayanak,dönem ve gerekçe gösterilir. Gerçek durum ve yeterli eğitim varsayımı ayrı sunulur. 0→1 hâlâ kırılgandır; yüzde kanıtlanmış risk azalması yazılmaz.

RF ekranı eğitim/doğrulama/test dönemlerini,model sürümünü,sınıf sayılarını ve Precision/Recall/F1’i gösterir. C’deki gelecek altı ayın gözlenmediği açıklanır. Model yokken risk görüntülenebilir,ama RF teslimi eksik olarak gösterilir.

## 4 Durum cache ve indirme

Kişi veya C değiştiğinde eski sonuçlar yeni başlık altında kalmaz. Cache anahtarı kaynak/config özeti,C,developer_id,model_id ve özellik/şema sürümünü kapsar. UI yeniden çizimi model eğitmez veya kaynak dosyaları değiştirmez.

Risk/öneri CSV ve AnalysisBundle JSON indirmesi run_id,C,alt pencere tarihleri ve gerçek/varsayımsal ayrımını korur. NaN/Infinity ve ham e-posta yazılmaz. Uzun isimler ve metinler güvenle gösterilir.

Boş grafik,teknik katkısı olmayan kişi,risk yok,aday yok,partial veri,model yok ve şema uyuşmazlığı anlamlı durum üretir. Eksik bileşen gerçek sıfır başarı diye gösterilmez.

## 5 Çalıştırma ve kabul

Kişi 2 başlangıç pyproject.toml, .gitignore, temel README ve ilk ortam/lock dosyasını oluşturur. Kişi 5 bu yapıyı kullanarak python -m devrescue.pipeline --config config/default.json ve streamlit run app.py komutlarını gerçekten çalıştırır, uygulama/pipeline içeriğini ve README’nin veri/eğitim/açılış adımlarını tamamlar. Sonraki paket değişiklikleri ilgili rolün testli PR’ıyla yapılır; kişisel mutlak yollar koda girmez.

KAB05’in uygulayıcısı bu roldür: mevcut bağa RF çağırmama, aktif modül katkıcısı filtresi, aday/modül benzersizliği, S=T=0, eşit skor, sıfır aday ve 0–3 sonuç test edilir. KAB06/KAB07/KAB08 ile kişi/C değişimi, cache, pencere etiketi, model eksikliği, indirme ve temiz kurulum doğrulanır. Kişi 4 öneri sonuçlarını bağımsız kontrol eder.

G0’da Kişi 2’nin repo başlangıcından feature dalı açılır; fixture önerileri ve UI uygulama iskeleti hazırlanır. G1 aday filtreleri/puanlama; G2 gerçek risk/PairScore adaptörleri ve hazır görseller; G3 gerçek RF ile öneri/UI demosu; G4 temiz kurulum, README ve sunum provası tamamlanır. GitHub repo dosya yapısını oluşturma bu rolün teslim şartı değildir.

Bağımsız inceleme görevi Kişi 4’ün sosyal metrik/risk/görselleridir. Kişi 1 UI ve temiz kurulumu, Kişi 4 öneri motorunu inceler. Herkes kendi yöntem ve test metnini teslim eder; Kişi 5 öneri/kullanım bölümünü yazar ve biçim birleşimini koordine eder.

## 6 Tamamlandı ölçütü

Başka ekip üyesi README ile projeyi açabilmeli; gerçek/sentetik ve tüm dönemler ayrılmalı; kaynak/model değişmemeli; hesaplanan sonuçlar doğru kişiye bağlanmalı ve eğitimli RF değerlendirmesi mevcut olmalıdır. Sadece fixture ile çalışan ekran veya RF’siz demo nihai tamamlanma değildir.


> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1EPheQmAtXocyRdrU1Q7KT0joAA3vQl1Tm66rVHIG6n0/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Kişi 2 Ağ Analizi PRD

Zeynep Işıl Pelit için önerilen rol | Sürüm 1.3 | 1 Aralık 2026

Bu belge kaynak proje raporuna ve Ortak PRD 1.3’ye bağlıdır. Bu rol ham dosya olaylarından modül/commit katkılarını üretir ve ortak grafik kurucuları sağlar. Sosyal merkezilik, topluluk ve görseller Kişi 4’te; öneri motoru Kişi 5’tedir.

## 1 Sahiplik ve iş yükü

GitHub repo/dosya iskeleti ve ilk kurulum bu role aittir. Ayrıca src/devrescue/data/technical.py, config/modules, resolve_technical_events, build_snapshot ve ortak cosine bu rolün teknik alanıdır. Sosyal metrik/görseller Kişi 4, kimlik eşleme Kişi 1, ML Kişi 3, öneri ve uygulama entegrasyonu Kişi 5’tedir.

| Paket | İş | Puan |
| --- | --- | --- |
| A1 | Modül alt proje ve rename dönüşümü | 7 |
| A2 | Teknik katkı tekilleştirme ve kalite | 4 |
| A3 | H R12 ve F6 grafik kurucuları | 6 |
| A4 | Ortak cosine ve fixture desteği | 3 |
| A5 | Repo başlangıcı test teknik yöntem ve inceleme | 6 |

Toplam 26 göreli puandır: önceki 24 puanlık çekirdek teknik işe, Ömer’den aktarılan bir defalık repo kurulumu için 2 puan eklenmiştir. Bu aktarım sürekli tüm ortak dosyaları bu kişinin düzenlemesi anlamına gelmez. Teknik geliştirici izdüşümü yardımcı anlatımdır; yeni model veya zorunlu ek analiz yapılmaz.

## 2 Kesin fonksiyonlar

resolve_technical_events(raw_commit_files,identity_snapshot,cutoff,module_rules) → TechnicalEventBundle; build_snapshot(asof_events,start,end,purpose) → GraphSnapshot uygulanır. Teknik yardımcı contributions,module_map,quality,metadata üretir ve yalnız cutoff öncesi kimlik/rename kanıtını kullanır. Kimlik tahmin etmez ve Kişi 1’i geri çağırmaz; böylece döngüsel bağımlılık oluşmaz.

cosine_similarity(vector_a,vector_b) ortak saf yardımcıdır; aynı modül sözlüğüne hizalı vektörlerde çalışır, sıfır normda 0 döner. Kişi 3 F6, Kişi 5 öneri motorunda R12 vektörlerini verir. Pencereyi yardımcı gizlice seçmez.

Giriş AsOfEventBundle Kişi 1’den gelir. start dahil/end hariç filtre uygulanır; tarih çözümü ve kimlik eşleme yeniden yazılmaz. Giriş nesnesi değişmez. Metadata purpose,asof_cutoff,window_start/window_end ve düğüm evrenini açıkça taşır.

## 3 Grafiklerin farklı görevleri

H(C) tarihsel sosyal ve teknik görünümü taşır. Tarihsel sosyal düğümler yalnız geçerli yorum uçlarıdır. PageRank,diğer sosyal metrikler ve sosyal ayrılma H.social üzerinde yapılır. Teknik katkıcılar sırf mevcut oldukları için bu sosyal ağa eklenmez.

R12(C),son 12 ayın aktif teknik görünümüdür. Aktif modül katkıları burada tutulur; sosyal metriklerin tarihsel ağını değiştirmez. technical_active amacında sosyal alanlar kullanılmayan boş alanlar olarak açıkça işaretlenebilir.

F6(t),ML’nin altı aylık görünümüdür. U6’daki teknik katkıcılar sosyal izole olarak bu ML grafiğinde korunur. Bu düğüm evreni kaynak raporun 167 sosyal düğümlü tarihsel sayımıyla karşılaştırılmaz.

Gs’de yorumlayan→PR yazarı yönü ve yorum sayısı ağırlığı kullanılır. Gu’da iki yön toplanır. Gt’de dev/module türleri ayrıdır; ağırlık tekil commit-modül sayısıdır. Kaynak sayımları yalnız eşleşen tarihsel görünümde kontrol edilir.

## 4 Teknik modül dönüşümü

Modül tanımı kaynak rapordaki Java paketleri ve language-adaptors/rxjava-contrib alt projeleridir. Alt proje önceliği, kaynak kökleri ve aynı paket adının farklı alt projelerde ayrılması config/modules altında tek kez uygulanır. Ana/test aynı modülde birleştirilir; build ve doküman dosyaları çıkarılır.

Tarihsel C görünümünde kanıtlı rename güncel modüle normalize edilir; ML görünümünde cutoff sonrası rename kullanılamaz. Silinen kaynak dosyası o tarihteki modülüne sayılır. Aynı SHA aynı modülde yalnız bir katkıdır; çok dosya ve merge çift sayılmaz. has_main/has_test işaretleri birleştirilir.

Kimlik çözülemeyen veya kaynak modülü belirlenemeyen katkılar karantinaya/teknik kalite raporuna gider. Modül bazlı unmatched_commit_count ve eksik dosya listeleri raporlanır. Teknik katkı sayısı, tekil commit sayısı ve grafik kenar sayısı ayrı doğrulanır.

Sosyal PageRank, degree, betweenness, closeness, density, Louvain ve görsellerin tek uygulayıcısı Kişi 4’tür. Kişi 2 yalnız doğru düğüm, kenar, yön, ağırlık ve dönem grafiğini sağlar. Görsel filtre metrik girdisini değiştirmez.

## 5 Testler ve teslim

Teknik dönüşüm testleri aynı commitin çok dosyasını tek katkı sayma, çok modül ayrımı, ana/test birleştirme, alt proje çakışması, kaynak dışlama, silme, rename ve kimlik/UTC sınırlarını kapsar. Grafik testi A→B iki ve B→A üç yorumun Gu’da 5 olmasıdır; teknik ortak modül sosyal bağ üretmez.

H’ye teknik izole eklenmemesi, F6’da U6’nın korunması ve pencere dışı olayların etkisizliği test edilir. Cosine sıfır, aynı, ayrık vektör ve ortak sözlük hizalamasıyla doğrulanır. Merkezilik/Louvain/çizim testleri Kişi 4’ün sorumluluğudur.

contributions.csv, module_map.csv, teknik quality_report, GraphSnapshot örnekleri, modül kuralları ve teknik veri/topoloji yöntem metni teslim edilir. Kişi 4’e ağ görseli için doğru düğüm/kenar tablosu sağlanır. Kişi 1 teknik çıktı dosyalarını birleşik manifestte kullanır; yeniden hesaplamaz.

## 6 Takvim inceleme ve bitiş

G0’da repo iskeleti, pyproject.toml, .gitignore, ilk README, temel ortam/lock dosyası ve paket başlangıçları bir başlangıç PR’ıyla teslim edilir. app.py ve pipeline.py burada yalnız başlangıç dosyasıdır; uygulama içeriğini Kişi 5 yazar. contracts/types.py dosyasının içeriğini Kişi 1 tamamlar. Ardından fixture teknik dönüşümü ve grafikler hazırlanır. G1 modül kuralları/testler; G2 gerçek katkılar ve H/R12/F6; G3 as-of/tüketici uyumu; G4 teknik sunum tamamlanır.

Kişi 2 src/devrescue/{data,graphs,ml,analysis,visuals,risk,recommendations,ui}, tests/fixtures, config, contracts ve docs yapısını hazırlar; boş klasörleri Git’te tutacak dosyaları ve gerekli __init__.py dosyalarını ekler. .gitignore ham veri, .venv, sırlar, cache ve büyük üretilmiş çıktıları dışlar. Başlangıç birleşince herkes kendi dalında çalışır. Gerçek veri G2’de zorunludur; fixture ile erken başlanır. Kişi 5, build_analysis_context ve pipeline uygulamasıyla modülleri birleştirir; Kişi 2 entegrasyon algoritmasını üstlenmez.

Bağımsız inceleme görevi Kişi 1’in veri/kimlik çıktılarıdır; bu rolü Kişi 3 inceler. Teknik dönüşüm, grafik ve cosine testleri ile raporun modül/topoloji bölümü tamamlandığında rol bitmiş sayılır. Sosyal metrik ve topluluk raporu Kişi 4’e aittir.


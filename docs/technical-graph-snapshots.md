# Kişi 2 A3 — grafik tabloları

Mevcut build_snapshot(asof_events,start,end,purpose) imzası ve GraphSnapshot
korunur. Yalnız builders.py, kendi testleri ve bu teknik belge değişir.
Ortak sözleşme, kimlik, sosyal temizlik, ML, metrik, risk ve UI kodu değiştirilmez.

## Görünümler

- historical: start=None, yorum uçları sosyal düğüm evrenidir. Teknik katkıcı
  olmak tek başına sosyal düğüm oluşturmaz. Tarihsel teknik alanlar da üretilir.
- technical_active: çağıranın verdiği [start,end) teknik penceresi. Sosyal alanlar
  açıkça kullanılmayan boş tuple'lardır; tarihsel sosyal grafiğin yerini almaz.
- ml: çağıranın verdiği [start,end) penceresinde sosyal olay uçları ile eşlenmiş
  teknik katkıcıların birleşimi U6 sosyal düğüm evrenidir. Teknik izoleler korunur.

Pencerelerin 6/12 takvim ayı sınırlarını çağıran seçer; bu yardımcı gizlice pencere
seçmez. Tarihler UTC datetime. end, giriş metadata.analysis_cutoff ile aynı
olmalıdır. Daha sonraki kimlik/rename çözümlemesini taşıyan as-of paketini daha
erken ML kesimi için yeniden kullanmak kabul edilmez.

## Kenarlar

Sosyal kenar src=commenter_id, dst=author_id, weight=yorum sayısıdır. Teknik
kenar developer_id,module_id,weight taşır. Ağırlık mevcut tekilleştirme yardımcısı
ile hesaplanan tekil SHA–modül katkısıdır. Ham dosyalar tekrar sayılmaz.

build_undirected_social_edges(snapshot), Gs'nin iki yönünü toplayan Gu kenar
listesini verir: A→B=2, B→A=3 ise A—B=5. NetworkX tüketicisi düğümleri ayrıca
snapshot.social_nodes üzerinden eklemelidir; böylece ML izoleleri kaybolmaz.
Teknik ortak modül sosyal ilişki oluşturmaz.

## Giriş, kalite ve sahiplik

Girdi temiz AsOfEventBundle'dır. Tarih metni çözme ve sosyal temizlik yeniden
yazılmaz. Pencere içindeki self-loop veya yinelenen comment event_id açık hata
üretir; yardımcı bunları sessizce yeniden temizlemez. Girdi değiştirilmez;
çıktıdaki kenar dict'leri yeni nesnelerdir. Boş veri boş grafik üretir.

Metadata run_id, source_manifest_hash, config_hash, schema_version, status ve
warnings korunur; yalnız purpose ve window_start/window_end bu görünüm için
ayarlanır. Kısmi girdi ok gibi gösterilmez. Detaylı kalite raporu GraphSnapshot'a
yeni alan eklenerek taşınmaz; mevcut birleşik bağlamın kalite aktarımı Kişi 5'tedir.
Modüller kabul edilen pencere katkılarından gelir. Kimliği/modülü çözülemeyen
kayıtlardan sahte kenar veya modül üretilmez. Teknik düğüm çıkarma sırasında
modül düğümlerini koruma Kişi 4'ün simülasyonunun sorumluluğudur.

## Entegrasyon sınırı

Bu A3 parçası sentetik temiz kayıtlarla doğrulandı. Beyza'nın yeni as-of
aktarımı ve Nisanur'un gerçek deney akışıyla tümleşik kabul henüz yapılmadı.
SHA sabit referansı bu yardımcı tarafından okunmaz; Kişi 1/2 teknik katkı
katmanında çözülmüş developer_id kullanılır. Ortak kimlik sözleşmesi bu parçada
tek taraflı değiştirilmez. Yeni dönem, özellik veya model eklenmez.

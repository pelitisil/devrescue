# Kişi 2 teknik teslim dosyaları

Kişi 2 PRD bölüm 5'teki contributions.csv, module_map.csv, teknik quality_report
ve GraphSnapshot örnekleri için yerel dosya yazma yardımcısıdır. Mevcut teknik
ve grafik sonuçlarını kaydeder; veri okuma, kimlik çözümü, grafik hesaplama,
pipeline veya UI uygulamaz. Ortak tipler ve mevcut imzalar değiştirilmez.

## Kullanım

```python
from pathlib import Path
from devrescue.data.technical_exports import export_technical_artifacts

files = export_technical_artifacts(
    technical_bundle,
    Path("artifacts/technical/run-001"),
    data_mode="real",  # Sentetik girişte mutlaka "fixture" kullanılır.
    snapshots=(historical_snapshot, technical_active_snapshot, ml_snapshot),
)
```

Çağıran hazır paketleri sağlar; kendi sorumluluğundaki tarih pencerelerini ve
kimlik referansını seçer. Yardımcı analysis_cutoff eşitliğini denetler, daha
erken kesim için veri çözümlemez. Aynı kesimin üç görünümü birlikte verilebilir;
farklı ML dönemleri ayrı teknik paketler ve ayrı dizinler gerektirir.
Snapshots verilmeden yalnız teknik tablolar da yazılabilir.

Çıkış dizini yeni olmalıdır. Var olan dizine yazılmaz; önceki koşu ezilmez.
Şema, durum, UTC tarih ve JSON serileştirme denetimleri dosya yazmadan önce
yapılır. Disk/izin hataları çağırana iletilir; yarım yazılmış bir dizin başarılı
teslim sayılmamalı, yeni koşuda yeni bir dizin seçilmelidir.

## Dosyalar ve anlamları

- contributions.csv: commit_sha,developer_id,module_id,committed_at,has_main,
  has_test; pakette ek sütun varsa onlar da korunur. Tekilleştirme yeniden
  yapılmaz; sağlayıcının kanonik katkıları yazılır.
- module_map.csv: raw_path,module_id,rule_id,valid_from,valid_to,evidence_id
  ile pakette bulunan diğer tüm alanlar. Olay bazlı kayıtlar birleştirilmez.
- quality_report.json: orijinal metadata, teknik quality ve açık data_mode.
- snapshot_historical.json / snapshot_technical_active.json / snapshot_ml.json:
  yalnız verilmiş görünümler; tüm düğümler, kenarlar ve metadata korunur.
- technical_artifacts.json: data_mode, metadata ve diğer teslim dosyalarının
  SHA256 özetleri. Bu yerel teknik dosya listesi ortak kaynak manifestinin
  yerine geçmez; kendi kendisinin hash'ini içermez.

CSV UTF-8 ve sabit LF satır sonuyla yazılır. Boolean hücreler true/false,
UTC datetime değerleri ISO 8601, iç içe dict/list/tuple hücreleri JSON'dur.
None boş hücredir; valid_to boşluğu geçerlilik bitişinin bilinmediğini gösterir.
Boş tablolar başlık taşır; sahte satır üretilmez. Aynı sıralı girdiler aynı
dosya baytlarını üretir; çalışma zamanı eklenmez.

## Kalite, gizlilik ve sahiplik sınırı

partial durumu, uyarılar, bilinmeyen kaynak manifest hash'i ve çözülemeyen
kayıtlar aynen korunur. Bu yardımcı bir paketi ok durumuna yükseltmez veya
kaynak/kimlik referans sürümü uydurmaz. Kaynak provenansı upstream tarafından
sağlanır; henüz yoksa eksiklik görünür kalır.

module_map ve quality ham kaynak kayıtları, ad/e-posta içerebilir. Bu çıktılar
ekip içi denetim içindir; doğrudan genel UI indirmesi olarak sunulmaz.
Kişi 1 teknik çıktı dosyalarını ortak manifeste bağlar; Kişi 5 kendi
orkestrasyonundan yardımcıyı çağırabilir. Bu değişiklik onların dosyalarına
veya ortak sözleşmeye müdahale etmez.

## Kabul sınırı

11 odaklı test: gerçek teknik sağlayıcıyla sentetik girdide tekilleştirme ve
çözülemeyen kayıtların korunması; CSV/JSON zaman/kanıt aktarımı; ML izoleleri;
boş tablolar; aynı girdide aynı bayt/hash; eski koşuyu ezmeme; hatalı şema,
durum, tarih, mod ve snapshot kesimi. Sentetik örnekler üretim sonucu değildir.
Ortak SHA referansının entegrasyonu ve gerçek H/R12/F6 kabulü hâlâ ayrıdır.

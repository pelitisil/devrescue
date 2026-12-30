# KAB03 ve KAB05 teknik inceleme kaydı

30 Aralık 2026. İncelenen `develop` sürümü `b8f61ad01d9b9d5b12653bda4a9b438e46bf3634`. İnceleme rolü Kişi 4. Sonuçlar, aşağıdaki sentetik kabul senaryoları için uygundur. Kişisel akran onayı ekip inceleme kaydında Elif tarafından verilir. [Ortak PRD kabul maddeleri](prd/00_Ortak_PRD_1_3.md#15-kabul-testleri-ve-kaynak-eşleşmesi)

## KAB03 · Zamansal ML paketi

- Kesim anındaki ve sonraki olaylar geçmiş adayları ve özellik vektörlerini değiştirmedi. Gelecekteki kimlik ve yeniden adlandırma kanıtı geçmişe uygulanmadı. [Grafik ve ML entegrasyon testi](../tests/integration/test_graph_ml_scoring.py) · [Kimlik testleri](../tests/data/test_identity.py) · [Teknik olay testleri](../tests/data/test_technical_events.py)
- Eski sosyal bağlar adaylara girmedi. Yorumu hangi geliştiricinin yazdığı ikilinin gelecek etiketini değiştirmedi. Negatif örnekleme eğitimle sınırlı kaldı. Test etiketlerinin değiştirilmesi seçilen eşiği ve son modeli değiştirmedi. [Veri kümesi](../tests/ml/test_dataset.py) · [Etiketler](../tests/ml/test_labels.py) · [Örnekleme](../tests/ml/test_sampling.py) · [Eğitim testleri](../tests/ml/test_training.py)
- Teslim edilen model için PR #32’deki veri kapsamı ve proxy açıklaması geçerlidir. Bu inceleme, sentetik testleri yeniden çalıştırdı. RxJava modelinin eğitimi ve gerçek test ölçümlerinin tekrarı bu incelemenin kapsamı dışındadır. [ML teslimi](https://github.com/pelitisil/devrescue/pull/32)

## KAB05 · Öneri motoru

- Tarihsel sosyal bağı olan çift RF’ye gönderilmedi. Son altı aydaki sessizlik önceki bağı korudu. Hedef modülün aktif katkıcısı ve `S=T=0` olan aday elendi. Aday ve modül tekrar etmeden en fazla üç öneri çıktı.
- `a_after=0` iken varsayımsal `a_potential=1` kırılgan kaldı. `a_after=1` iken `a_potential=2` katkıcı sayısı eşiğinin dışına çıktı. Öneri çıktısı ile gerçek commit sayıları ayrı kaldı. [Kural ve sınır testleri](../tests/recommendations/test_engine.py)
- Ayrı el hesabında `A→B` için 2 ve `B→A` için 3 yorum, `S=0.5` verdi. Ayrılma öncesi teknik vektörler `(10,4)` ve `(0,4)` için `T=4/√116`, modül riski `R=1` ve öneri puanı yaklaşık `0.5614` elde edildi. RF çağrılmadı. Öneriyi üretmek girdi grafiğini ve riskteki 10 katkıyı değiştirmedi.

## Test kanıtı

```sh
python -m pytest -q tests/ml tests/integration/test_graph_ml_scoring.py tests/data/test_technical_events.py tests/data/test_identity.py tests/recommendations
```

Bu komutta **443 test geçti**. İnceleme kapsamında ML ve öneri motorunun uygulama dosyalarında değişiklik yapılmadı.

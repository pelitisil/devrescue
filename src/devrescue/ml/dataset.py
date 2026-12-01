"""İçerik sahibi: Kişi 3 — Nisanur Gören. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import CleanEventBundle, Row, TemporalDataset
from devrescue.errors import ModuleNotReady


def build_temporal_dataset(clean_events: CleanEventBundle, split_spec: Row) -> TemporalDataset:
    """Aday/X geçmişten; y ayrı hedef yorumlarından. Rastgele train/test ayrımı yapılmaz."""
    raise ModuleNotReady("build_temporal_dataset", "Kişi 3 — Nisanur Gören")

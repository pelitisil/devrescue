"""İçerik sahibi: Kişi 4 — Elif Nur Aydın. Başlangıç dosyası; analiz uygulanmadı."""

from pathlib import Path

from contracts.types import GraphSnapshot, MetricsBundle, VisualBundle
from devrescue.errors import ModuleNotReady


def render_networks(
    snapshot: GraphSnapshot, metrics: MetricsBundle, output_dir: Path
) -> VisualBundle:
    """Ok/yön/ağırlık/tür lejantlı hazır görseller. UI tekrar çizmez."""
    raise ModuleNotReady("render_networks", "Kişi 4 — Elif Nur Aydın")

"""İçerik sahibi: Kişi 2 — Zeynep Işıl Pelit. Başlangıç dosyası; analiz uygulanmadı."""

from datetime import datetime

from contracts.types import AsOfEventBundle, GraphSnapshot, Purpose
from devrescue.errors import ModuleNotReady


def build_snapshot(
    asof_events: AsOfEventBundle, start: datetime | None, end: datetime, purpose: Purpose
) -> GraphSnapshot:
    """historical, technical_active ve ml görünümlerini ayrı üret."""
    raise ModuleNotReady("build_snapshot", "Kişi 2 — Zeynep Işıl Pelit")

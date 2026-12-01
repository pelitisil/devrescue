"""İçerik sahibi: Kişi 1 — Beyza Ayan. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import CleanEventBundle
from devrescue.config import ProjectConfig
from devrescue.errors import ModuleNotReady


def load_events(config: ProjectConfig) -> CleanEventBundle:
    """Ham JSON, kimlik kanıtları ve temiz olayların giriş yüzeyi."""
    raise ModuleNotReady("load_events", "Kişi 1 — Beyza Ayan")

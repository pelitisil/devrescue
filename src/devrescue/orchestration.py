"""İçerik sahibi: Kişi 5 — Ömer Faruk Bakırcı. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import AnalysisBundle
from devrescue.config import ProjectConfig
from devrescue.errors import ModuleNotReady


def assemble_analysis(config: ProjectConfig) -> AnalysisBundle:
    """Alan fonksiyonlarını çağır; hiçbir veri/ML/risk hesabını yeniden yazma."""
    raise ModuleNotReady("assemble_analysis", "Kişi 5 — Ömer Faruk Bakırcı")

"""İçerik sahibi: Kişi 5 — Ömer Faruk Bakırcı. Başlangıç dosyası; analiz uygulanmadı."""

from datetime import datetime

from contracts.types import AnalysisContext, CleanEventBundle, Row
from devrescue.errors import ModuleNotReady


def build_analysis_context(
    clean_events: CleanEventBundle, cutoff: datetime, model_info: Row
) -> AnalysisContext:
    """H, R12, F6 ve tüm geçmiş çiftleri ortak C kesiminde birleştir."""
    raise ModuleNotReady("build_analysis_context", "Kişi 5 — Ömer Faruk Bakırcı")

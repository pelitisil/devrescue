"""İçerik sahibi: Kişi 5 — Ömer Faruk Bakırcı. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import AnalysisContext, Recommendation, RemovalResult, ScoreProvider
from devrescue.errors import ModuleNotReady


def recommend(
    context: AnalysisContext, removal: RemovalResult, score_provider: ScoreProvider, limit: int = 3
) -> list[Recommendation]:
    """0–3 benzersiz aday/modül; sabit 0.50S+0.30T+0.20R. Gerçek d silinmeden puanla."""
    raise ModuleNotReady("recommend", "Kişi 5 — Ömer Faruk Bakırcı")

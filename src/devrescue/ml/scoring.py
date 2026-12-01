"""İçerik sahibi: Kişi 3 — Nisanur Gören. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import AnalysisContext, ModelBundle, PairScore
from devrescue.errors import ModuleNotReady


def score_pairs(
    context: AnalysisContext, pairs: list[tuple[str, str]], model: ModelBundle
) -> list[PairScore]:
    """Yalnız yeni bağ/U6 uygun çift; gerçek olasılık kesinliği iddia edilmez."""
    raise ModuleNotReady("score_pairs", "Kişi 3 — Nisanur Gören")

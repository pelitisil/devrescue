"""İçerik sahibi: Kişi 3 — Nisanur Gören. Başlangıç dosyası; analiz uygulanmadı."""

from contracts.types import ModelBundle, TemporalDataset
from devrescue.config import ProjectConfig
from devrescue.errors import ModuleNotReady


def train_and_evaluate(dataset: TemporalDataset, config: ProjectConfig) -> ModelBundle:
    """Tek RF, validation eşiği ve kilitli 2015 testi. Testle ayar yapılmaz."""
    raise ModuleNotReady("train_and_evaluate", "Kişi 3 — Nisanur Gören")

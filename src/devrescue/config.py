"""Çalışan başlangıç yapılandırma denetimi; analiz algoritması değildir."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contracts.types import SCHEMA_VERSION

PATH_KEYS = (
    "raw_data_path",
    "artifact_dir",
    "bot_rules_path",
    "identity_rules_path",
    "module_rules_path",
    "model_path",
    "splits_path",
)


class ConfigError(ValueError):
    """Girdi eksik veya PRD ile uyumsuz."""


@dataclass(frozen=True)
class ProjectConfig:
    path: Path
    root: Path
    values: dict[str, Any]

    def resolve(self, key: str) -> Path:
        value = Path(self.values[key])
        return value.resolve() if value.is_absolute() else (self.root / value).resolve()

    @property
    def cutoff(self) -> datetime:
        return parse_utc(self.values["analysis_cutoff"])


def parse_utc(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ConfigError("Geçerli ISO 8601 tarihi gerekli.") from exc
    if result.tzinfo is None or result.utcoffset() != timezone.utc.utcoffset(result):
        raise ConfigError("Tarih UTC ve saat dilimi bilgili olmalı; örnek: 2015-08-06T00:00:00Z.")
    return result.astimezone(timezone.utc)


def load_config(path: str | Path) -> ProjectConfig:
    config_path = Path(path).expanduser().resolve()
    try:
        values = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"Yapılandırma okunamadı: {config_path}") from exc
    if not isinstance(values, dict):
        raise ConfigError("Yapılandırma bir JSON nesnesi olmalı.")
    fixed = {
        "schema_version": SCHEMA_VERSION,
        "risk_months": 12,
        "feature_months": 6,
        "seed": 42,
        "max_recommendations": 3,
    }
    for key, expected in fixed.items():
        if type(values.get(key)) is not int or values[key] != expected:
            raise ConfigError(f"PRD 1.3 için {key}={expected} olmalı.")
    for key in PATH_KEYS:
        if not isinstance(values.get(key), str) or not values[key].strip():
            raise ConfigError(f"Zorunlu yol eksik: {key}")
    parse_utc(values.get("analysis_cutoff"))
    weights = values.get("score_weights")
    if weights != {"social": 0.50, "technical": 0.30, "risk": 0.20}:
        raise ConfigError("PRD skor ağırlıkları social=0.50, technical=0.30, risk=0.20 olmalı.")
    root = (config_path.parent / values.get("project_root", "..")).resolve()
    return ProjectConfig(config_path, root, values)

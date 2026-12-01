"""G0 başlangıç sözleşmesi; Beyza ve ekip alanları onaylayıp dondurmalıdır.

Buradaki boş varsayılanlar analiz sonucu değildir. İş kuralları ilgili modüllerdedir.
GraphSnapshot tek görünüm, AnalysisContext farklı görünümleri birleştiren nesnedir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Protocol

SCHEMA_VERSION = 3
FEATURE_COLUMNS = (
    "common_neighbors",
    "jaccard",
    "common_modules",
    "technical_cosine",
    "degree_min",
    "degree_max",
)
Row = dict[str, Any]
Status = Literal["ok", "partial", "unsupported", "error"]
Purpose = Literal["historical", "technical_active", "ml"]
ErrorCode = Literal[
    "INVALID_INPUT",
    "SCHEMA_MISMATCH",
    "MISSING_DATA",
    "INCOMPLETE_HORIZON",
    "IDENTITY_CONFLICT",
    "MODEL_UNAVAILABLE",
    "METRIC_FAILURE",
]


@dataclass(frozen=True, kw_only=True)
class Metadata:
    run_id: str
    source_manifest_hash: str
    config_hash: str
    analysis_cutoff: datetime
    purpose: str
    status: Status
    warnings: tuple[str, ...] = ()
    schema_version: int = SCHEMA_VERSION
    window_start: datetime | None = None
    window_end: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class CleanEventBundle:
    metadata: Metadata
    raw_comments: tuple[Row, ...]
    raw_commit_files: tuple[Row, ...]
    identity_map: tuple[Row, ...]
    module_rules: Row
    quality: Row


@dataclass(frozen=True, kw_only=True)
class TechnicalEventBundle:
    metadata: Metadata
    contributions: tuple[Row, ...]
    module_map: tuple[Row, ...]
    quality: Row


@dataclass(frozen=True, kw_only=True)
class AsOfEventBundle:
    metadata: Metadata
    developers: tuple[Row, ...]
    comments: tuple[Row, ...]
    contributions: tuple[Row, ...]
    module_map: tuple[Row, ...]
    quality: Row


@dataclass(frozen=True, kw_only=True)
class GraphSnapshot:
    metadata: Metadata
    social_nodes: tuple[str, ...]
    social_edges: tuple[Row, ...]
    technical_developers: tuple[str, ...]
    modules: tuple[str, ...]
    technical_edges: tuple[Row, ...]


@dataclass(frozen=True, kw_only=True)
class MetricsBundle:
    metadata: Metadata
    developer_metrics: tuple[Row, ...]
    graph_summary: Row
    community_id: dict[str, int]
    parameters: Row
    graph_type: str


@dataclass(frozen=True, kw_only=True)
class VisualBundle:
    metadata: Metadata
    files: tuple[Path, ...]
    captions: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class TemporalDataset:
    # cutoff,u,v, özellik sütunları, y, split ve label_end denetim sütunları.
    # y/cutoff/kimlikler modele girdi OLMAZ.
    rows: tuple[Row, ...]
    feature_columns: tuple[str, ...] = FEATURE_COLUMNS
    quality: Row = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class ModelBundle:
    model: Any
    model_id: str
    feature_columns: tuple[str, ...]
    feature_schema_version: int
    model_card: Row
    evaluation: Row
    artifact_paths: dict[str, Path]


@dataclass(frozen=True, kw_only=True)
class AnalysisContext:
    metadata: Metadata
    historical_snapshot: GraphSnapshot
    technical_active_snapshot: GraphSnapshot
    ml_snapshot: GraphSnapshot
    history_social_pairs: frozenset[tuple[str, str]]
    quality: Row
    model_info: Row


@dataclass(frozen=True, kw_only=True)
class PairScore:
    u: str
    v: str
    score: float | None
    score_type: Literal["rf_uncalibrated", "unavailable"]
    eligible: bool
    reason: str
    model_id: str | None
    feature_cutoff: datetime


@dataclass(frozen=True, kw_only=True)
class RemovalResult:
    metadata: Metadata
    developer_id: str
    before: Row
    after: Row
    affected_modules: tuple[Row, ...]
    preexisting_fragile: tuple[Row, ...]
    coverage_warnings: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Recommendation:
    rank: int
    developer_id: str
    candidate_id: str
    module_id: str
    S: float
    T: float
    R: float
    score: float
    social_basis: Literal["existing", "new_predicted", "technical_only"]
    reason: str
    potential_after: Row
    metadata: Metadata


class ScoreProvider(Protocol):
    def __call__(self, pairs: list[tuple[str, str]]) -> list[PairScore]: ...


@dataclass(frozen=True, kw_only=True)
class AnalysisBundle:
    metadata: Metadata
    quality: Row
    historical_metrics: MetricsBundle
    removal: RemovalResult | None
    recommendations: tuple[Recommendation, ...]
    model_card: Row
    evaluation: Row

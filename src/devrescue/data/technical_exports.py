"""Person 2's internal technical handoff files; no analysis or orchestration."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from contracts.types import SCHEMA_VERSION, GraphSnapshot, Metadata, Row, TechnicalEventBundle

_CONTRIBUTION_COLUMNS = (
    "commit_sha",
    "developer_id",
    "module_id",
    "committed_at",
    "has_main",
    "has_test",
)
_MODULE_COLUMNS = ("raw_path", "module_id", "rule_id", "valid_from", "valid_to", "evidence_id")


def export_technical_artifacts(
    technical: TechnicalEventBundle,
    output_dir: Path,
    *,
    data_mode: Literal["fixture", "real"],
    snapshots: tuple[GraphSnapshot, ...] = (),
) -> tuple[Path, ...]:
    """Serialize existing results into a fresh directory, without recomputing.

    The caller owns data_mode, windows and provenance. Empty/partial metadata
    stays empty/partial. Internal quality and module records may contain author
    details and must not be exposed directly as public UI downloads.
    """
    if data_mode not in {"fixture", "real"}:
        raise ValueError("data_mode must explicitly be fixture or real.")
    _metadata(technical.metadata)
    contribution_extras = sorted(
        {key for row in technical.contributions for key in row} - set(_CONTRIBUTION_COLUMNS)
    )
    module_extras = sorted(
        {key for row in technical.module_map for key in row} - set(_MODULE_COLUMNS)
    )
    files = {
        "contributions.csv": _csv(
            technical.contributions, (*_CONTRIBUTION_COLUMNS, *contribution_extras)
        ),
        "module_map.csv": _csv(technical.module_map, (*_MODULE_COLUMNS, *module_extras)),
        "quality_report.json": _json(
            {
                "data_mode": data_mode,
                "metadata": asdict(technical.metadata),
                "quality": technical.quality,
            }
        ),
    }
    seen = set()
    for snapshot in snapshots:
        _metadata(snapshot.metadata)
        purpose = snapshot.metadata.purpose
        if purpose not in {"historical", "technical_active", "ml"} or purpose in seen:
            raise ValueError("Snapshots must have distinct supported purposes.")
        if snapshot.metadata.analysis_cutoff != technical.metadata.analysis_cutoff:
            raise ValueError("Technical bundle and snapshots must have the same cutoff.")
        seen.add(purpose)
        files[f"snapshot_{purpose}.json"] = _json(
            {
                "data_mode": data_mode,
                "snapshot": asdict(snapshot),
            }
        )
    files["technical_artifacts.json"] = _json(
        {
            "artifact_kind": "technical_handoff",
            "data_mode": data_mode,
            "metadata": asdict(technical.metadata),
            "files": {
                name: {"sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}
                for name, content in sorted(files.items())
            },
        }
    )
    # Serialize and validate before touching disk; do not overwrite prior runs.
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    for name, content in sorted(files.items()):
        (output_dir / name).write_bytes(content.encode("utf-8"))
    return tuple(output_dir / name for name in sorted(files))


def _metadata(metadata: Metadata) -> None:
    if metadata.schema_version != SCHEMA_VERSION or metadata.status not in {"ok", "partial"}:
        raise ValueError("Only compatible ok/partial results can be exported.")
    _datetime(metadata.analysis_cutoff)
    for value in (metadata.window_start, metadata.window_end):
        if value is not None:
            _datetime(value)


def _datetime(value: object) -> str:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("Export timestamps must be parsed UTC datetimes.")
    return value.isoformat()


def _encode(value: object) -> str:
    if isinstance(value, datetime):
        return _datetime(value)
    raise TypeError(f"Unsupported artifact value: {type(value).__name__}")


def _json(value: object) -> str:
    return (
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False, default=_encode
        )
        + "\n"
    )


def _csv(rows: tuple[Row, ...], columns: tuple[str, ...]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        cells = {}
        for key, value in row.items():
            if isinstance(value, datetime):
                value = _datetime(value)
            elif isinstance(value, (dict, list, tuple, bool)):
                value = json.dumps(
                    value, ensure_ascii=False, sort_keys=True, allow_nan=False, default=_encode
                )
            cells[key] = value
        writer.writerow(cells)
    return stream.getvalue()

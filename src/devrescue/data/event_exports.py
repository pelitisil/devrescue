"""Local, deterministic historical handoff for the verified RxJava provider."""

import argparse
import csv
import io
import json
import re
import stat
import subprocess
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import contracts.types
from contracts.types import SCHEMA_VERSION, Row, TechnicalEventBundle
from devrescue.config import ProjectConfig, load_config, parse_utc
from devrescue.context import build_analysis_context_from_asof, subtract_calendar_months
from devrescue.data.asof import get_events_asof
from devrescue.data.canonical_identity import IDENTITY_POLICY, REFERENCE_CUTOFF
from devrescue.data.event_audit import (
    developer_rows,
    graph_summary,
    quality_report,
    sha_evidence,
    social_audit,
    source_comparison,
)
from devrescue.data.raw_io import load_events
from devrescue.data.technical import _digest as module_digest
from devrescue.data.technical_exports import (
    _CONTRIBUTION_COLUMNS,
    _MODULE_COLUMNS,
    export_technical_artifacts,
)
from devrescue.data.technical_input import REFERENCE_HASH, VERSION, _decode, _is_digest, _text

DEVELOPERS = ("developer_id", "login", "display_name", "first_seen_at")
COMMENTS = ("event_id", "pr_id", "commenter_id", "author_id", "created_at", "comment_kind")
IDENTITY = (
    "raw_author_key",
    "developer_id",
    "evidence_type",
    "evidence_id",
    "available_at",
    "status",
    "github_user_id",
    "identity_policy",
    "reason_code",
    "observed_on",
    "sha_reference_version",
    "sha_reference_manifest_hash",
    "source_path",
)
AUDIT = ("source_path", "event_id", "reason", "source_reason")
COMPARISON = ("metric", "reference", "current", "difference", "comparability", "reason", "source")
ARTIFACT_KIND = "historical_event_delivery"
ARTIFACT_VERSION = 1
IDENTITY_SCOPE = {
    "identity_map.csv": "pre-cutoff direct login observations and SHA keys of pre-cutoff file events",
    "internal/archive_only_sha.csv": "reference keys without pre-cutoff file events",
}
CSV_COLUMNS = {
    "developers.csv": DEVELOPERS,
    "comments.csv": COMMENTS,
    "identity_map.csv": IDENTITY,
    "internal/archive_only_sha.csv": IDENTITY,
    "internal/comment_audit.csv": AUDIT,
    "source_comparison.csv": COMPARISON,
    "technical/contributions.csv": _CONTRIBUTION_COLUMNS,
    "technical/module_map.csv": _MODULE_COLUMNS,
}
TECHNICAL_FILES = {"contributions.csv", "module_map.csv", "quality_report.json"}
REPORT_REFERENCES = {
    "technical_report": "technical/quality_report.json",
    "technical_manifest": "technical/technical_artifacts.json",
    "source_comparison": "source_comparison.csv",
}
PAYLOADS = {*CSV_COLUMNS, *REPORT_REFERENCES.values(), "quality_report.json"}
RULE_KEYS = ("module_rules_path", "identity_rules_path", "bot_rules_path")


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("Export requires UTC datetimes.")
    return value.isoformat()


def _write_json(path: Path, value: Row):
    text = json.dumps(
        value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False, default=_utc
    )
    path.write_bytes((text + "\n").encode("utf-8"))


def _write_csv(path, columns, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            cells = [row.get(key) for key in columns]
            for cell in cells:
                if cell is not None and not isinstance(cell, (str, int, datetime)):
                    raise ValueError("Unexpected CSV cell type.")
            writer.writerow(_utc(v) if isinstance(v, datetime) else v for v in cells)


def _sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _code_version() -> Row:
    package = Path(__file__).resolve().parents[1]
    root = package.parents[1]
    sources = [
        *package.glob("data/*.py"),
        *package.glob("graphs/*.py"),
        package / "config.py",
        package / "context.py",
        package / "errors.py",
        package / "__init__.py",
    ]
    hashes = {"src/" + p.relative_to(package.parent).as_posix(): _sha(p) for p in sources}
    hashes["contracts/types.py"] = _sha(Path(contracts.types.__file__))
    version = dict(head=None, dirty=None, technical_consumer_commit=None, source_sha256=hashes)
    if (root / ".git").exists():

        def git(*args):
            return subprocess.check_output(
                ["git", "--no-optional-locks", *args], cwd=root, text=True
            ).strip()

        technical = sorted(
            k
            for k in hashes
            if "/graphs/" in k or ("/data/technical" in k and not k.endswith("/technical_input.py"))
        )
        version.update(
            head=git("rev-parse", "HEAD"),
            dirty=bool(
                git(
                    "status",
                    "--porcelain",
                    "--untracked-files=normal",
                    "--",
                    "src",
                    "contracts",
                    "config",
                )
            ),
            technical_consumer_commit=git("log", "-1", "--format=%H", "--", *technical),
        )
    return version


def _physical(path: Path, *, directory: bool):
    # lstat before resolving or descending, including the manifest and the root.
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Package links and junctions are forbidden: {path.name}")
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode):
        raise ValueError(f"Unexpected package entry type: {path.name}")


def _package_paths(folder: Path, *, with_manifest: bool) -> dict[str, Path]:
    """Inspect the entire fixed-depth tree before reading any file contents."""
    _physical(folder, directory=True)
    root = folder.resolve(strict=True)
    required = PAYLOADS | ({"manifest.json"} if with_manifest else set())
    paths = {}
    # Never recurse into an entry discovered on disk. Only the two validated
    # subdirectories of a v1 package can be traversed.
    for parent in (root, root / "internal", root / "technical"):
        _physical(parent, directory=True)
        for entry in parent.iterdir():
            name = entry.relative_to(root).as_posix()
            is_dir = name in {"internal", "technical"}
            _physical(entry, directory=is_dir)
            if not entry.resolve(strict=True).is_relative_to(root):
                raise ValueError(f"Package entry outside delivery: {name}")
            if not is_dir:
                if name not in required:
                    raise ValueError(f"Unexpected package file: {name}")
                paths[name] = entry
    if required != paths.keys():
        raise ValueError(f"Missing package files: {sorted(required - paths.keys())}")
    return paths


def _inventory(paths: dict[str, Path]) -> tuple[Row, Row]:
    files = {}
    documents = {}
    for name in sorted(PAYLOADS):
        payload = paths[name].read_bytes()
        item = {"sha256": sha256(payload).hexdigest(), "size_bytes": len(payload)}
        if name in CSV_COLUMNS:
            try:
                reader = csv.reader(io.StringIO(payload.decode("utf-8"), newline=""), strict=True)
                columns = next(reader, [])
                required = CSV_COLUMNS[name]
                if (
                    tuple(columns[: len(required)]) != required
                    or (not name.startswith("technical/") and len(columns) != len(required))
                    or len(set(columns)) != len(columns)
                    or not all(columns)
                ):
                    raise ValueError(f"CSV column mismatch: {name}")
                count = 0
                for row in reader:
                    if len(row) != len(columns):
                        raise ValueError(f"CSV width mismatch: {name}, line {reader.line_num}")
                    count += 1
            except (UnicodeError, csv.Error) as exc:
                raise ValueError(f"Invalid CSV in {name}: {exc}") from exc
            item.update(columns=columns, rows=count)
        else:
            # Check the exact JSON bytes whose digest is recorded.
            documents[name] = _decode(payload, name, dict)
        files[name] = item
    return files, documents


def _object(parent: Row, field: str) -> Row:
    value = parent.get(field)
    if not isinstance(value, dict):
        raise ValueError(f"Missing or invalid object: {field}")
    return value


def _check_metadata(manifest: Row):
    meta = _object(manifest, "metadata")
    if (
        type(meta.get("schema_version")) is not int
        or meta["schema_version"] != SCHEMA_VERSION
        or meta.get("purpose") != "historical"
        or meta.get("status") != "partial"
        or not _text(meta.get("run_id"))
        or not _is_digest(meta.get("source_manifest_hash"))
        or not _is_digest(meta.get("config_hash"))
        or not _is_digest(manifest.get("technical_config_hash"))
        or not isinstance(meta.get("warnings"), list)
        or not all(map(_text, meta["warnings"]))
        or "rxjava_pr_comment_coverage_unverified" not in meta["warnings"]
        or meta.get("window_start", False) is not None
        or meta.get("window_end", False) is not None
    ):
        raise ValueError("Invalid historical delivery metadata.")
    cutoff = parse_utc(meta.get("analysis_cutoff"))
    if manifest["data_mode"] == "real" and cutoff != REFERENCE_CUTOFF:
        raise ValueError("Invalid final delivery cutoff.")
    expected = {
        key: {
            "start": subtract_calendar_months(cutoff, months).isoformat() if months else None,
            "end": cutoff.isoformat(),
        }
        for key, months in (("historical", 0), ("technical_active", 12), ("ml", 6))
    }
    if manifest.get("interval") != "[start,end)" or manifest.get("windows") != expected:
        raise ValueError("Invalid manifest windows.")
    provenance = _object(manifest, "identity_provenance")
    if (
        provenance.get("identity_policy") != IDENTITY_POLICY
        or provenance.get("observed_until", False) is not None
        or not _text(provenance.get("sha_reference_version"))
        or not _is_digest(provenance.get("sha_reference_manifest_hash"))
        or not _text(provenance.get("sha_observed_on"))
        or date.fromisoformat(provenance["sha_observed_on"]).isoformat()
        != provenance["sha_observed_on"]
        or manifest.get("label_horizon_status") != "INCOMPLETE_HORIZON"
    ):
        raise ValueError("Invalid identity provenance or observation horizon.")
    source = _object(manifest, "source")
    if manifest["data_mode"] == "real" and (
        not _text(source.get("name"))
        or not _text(source.get("doi"))
        or provenance["sha_reference_version"] != VERSION
        or provenance["sha_reference_manifest_hash"] != REFERENCE_HASH
    ):
        raise ValueError("Missing source or incompatible SHA reference.")


def _check_manifest(manifest: Row):
    if (
        manifest.get("artifact_kind") != ARTIFACT_KIND
        or type(manifest.get("artifact_version")) is not int
        or manifest["artifact_version"] != ARTIFACT_VERSION
        or type(manifest.get("schema_version")) is not int
        or manifest["schema_version"] != SCHEMA_VERSION
        or manifest.get("data_mode") not in ("fixture", "real")
    ):
        raise ValueError("Invalid artifact kind, version, schema or data mode.")
    if manifest.get("identity_scope") != IDENTITY_SCOPE:
        raise ValueError("Invalid identity_scope file references or descriptions.")
    if _object(manifest, "files").keys() != PAYLOADS:
        raise ValueError("Manifest file list mismatch.")
    _check_metadata(manifest)
    rules = _object(manifest, "rule_file_sha256")
    if rules.keys() != set(RULE_KEYS) or not all(map(_is_digest, rules.values())):
        raise ValueError("Invalid rule file hashes.")
    code = _object(manifest, "code")
    for field in ("head", "technical_consumer_commit"):
        if field not in code or (
            code[field] is not None
            and (not isinstance(code[field], str) or not re.fullmatch("[0-9a-f]{40}", code[field]))
        ):
            raise ValueError(f"Invalid code revision: {field}")
    if "dirty" not in code or (code["dirty"] is not None and type(code["dirty"]) is not bool):
        raise ValueError("Invalid dirty working tree flag.")
    hashes = _object(code, "source_sha256")
    if not {"contracts/types.py", "src/devrescue/data/event_exports.py"} <= hashes.keys():
        raise ValueError("Missing producer source hashes.")
    for name, digest in hashes.items():
        if not re.fullmatch(
            r"(?:contracts/types|src/devrescue/(?:\w+/)*\w+)\.py", name
        ) or not _is_digest(digest):
            raise ValueError(f"Invalid producer source reference: {name}")


def _check_reports(manifest: Row, documents: Row):
    for name, document in documents.items():
        version = _object(document, "metadata").get("schema_version")
        if type(version) is not int or version != SCHEMA_VERSION:
            raise ValueError(f"Invalid metadata.schema_version in {name}")

    report = documents["quality_report.json"]
    for field, name in REPORT_REFERENCES.items():
        if report.get(field) != name:
            raise ValueError(f"Invalid report file reference: {field}")
    for field in ("metadata", "data_mode", "identity_provenance", "label_horizon_status"):
        if report.get(field) != manifest[field]:
            raise ValueError(f"Quality report mismatch: {field}")
    for field in ("archive", "archive_comment_reconciliation", "cutoff", "graphs", "technical"):
        _object(report, field)
    technical = documents["technical/technical_artifacts.json"]
    summary = documents["technical/quality_report.json"]
    expected = manifest["metadata"] | {"config_hash": manifest["technical_config_hash"]}
    for doc in (technical, summary):
        if doc.get("data_mode") != manifest["data_mode"] or doc.get("metadata") != expected:
            raise ValueError("Technical delivery metadata mismatch.")
    if _object(summary, "quality").get("identity_provenance") != manifest["identity_provenance"]:
        raise ValueError("Technical identity provenance mismatch.")
    files = _object(technical, "files")
    if technical.get("artifact_kind") != "technical_handoff" or files.keys() != TECHNICAL_FILES:
        raise ValueError("Technical artifact kind or file list mismatch.")
    for name in TECHNICAL_FILES:
        spec = _object(files, name)
        actual = manifest["files"]["technical/" + name]
        # The current technical producer emits only sha256. Check optional sizes too.
        size = spec.get("size_bytes", actual["size_bytes"])
        if (
            not spec.keys() <= {"sha256", "size_bytes"}
            or spec.get("sha256") != actual["sha256"]
            or type(size) is not int
            or size != actual["size_bytes"]
        ):
            raise ValueError(f"Technical artifact hash or size mismatch: {name}")


def verify_delivery(folder: Path, expected_manifest_sha256: str) -> Row:
    """Validate a pinned V4 delivery. Never use manifest-provided paths for I/O."""
    try:
        paths = _package_paths(Path(folder), with_manifest=True)
        payload = paths["manifest.json"].read_bytes()
        if sha256(payload).hexdigest() != expected_manifest_sha256:
            raise ValueError("Manifest hash mismatch.")
        manifest = _decode(payload, "manifest.json", dict)
        _check_manifest(manifest)
        inventory, documents = _inventory(paths)
        for name, actual in inventory.items():
            spec = _object(manifest["files"], name)
            if (
                type(spec.get("size_bytes")) is not int
                or (name in CSV_COLUMNS and type(spec.get("rows")) is not int)
                or spec != actual
            ):
                raise ValueError(f"Output inventory mismatch: {name}")
        _check_reports(manifest, documents)
        return manifest
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Cannot inspect delivery: {exc}") from exc


def export_events(config: ProjectConfig, output_dir: Path, *, data_mode: str) -> str:
    """Create a new delivery and return its verified manifest SHA256."""
    folder = Path(output_dir)
    if folder.exists():
        raise FileExistsError(folder)
    if data_mode not in {"real", "fixture"}:
        raise ValueError("Expected real or fixture data_mode.")
    if data_mode == "real" and config.cutoff != REFERENCE_CUTOFF:
        raise ValueError("Real V4 delivery requires the final C cutoff.")
    if config.values.get("identity_policy", IDENTITY_POLICY) != IDENTITY_POLICY:
        raise ValueError("V4 delivery requires retrospective SHA standardization.")

    code = _code_version()
    rule_hashes = {key: _sha(config.resolve(key)) for key in RULE_KEYS}
    clean = load_events(config)
    events = get_events_asof(clean, config.cutoff)
    context = build_analysis_context_from_asof(events, config.cutoff, {})
    graphs = {
        "H": graph_summary(context.historical_snapshot),
        "R12": graph_summary(context.technical_active_snapshot),
        "F6": graph_summary(context.ml_snapshot),
    }
    source = (config.root / "docs/source_manifest.json").read_bytes()
    if sha256(source).hexdigest() != events.metadata.source_manifest_hash:
        raise ValueError("Source manifest changed during export.")
    dataset = {
        k: v
        for k, v in json.loads(source).get("dataset", {}).items()
        if k in {"name", "doi", "url", "license", "version", "title"}
    }
    if data_mode == "real" and not (dataset.get("name") and dataset.get("doi")):
        raise ValueError("Missing dataset name or DOI.")
    if any(_sha(config.resolve(k)) != digest for k, digest in rule_hashes.items()):
        raise ValueError("Rules changed during export.")

    excluded = set(clean.quality["_social_inputs"]["bot_logins"]) | {"ghost"}
    developers = developer_rows(events, excluded)
    sha, archive_only = sha_evidence(clean, events)
    social, audit = social_audit(clean, events)
    report = quality_report(events, graphs, social, sha, archive_only, data_mode)
    technical = TechnicalEventBundle(
        metadata=replace(events.metadata, config_hash=module_digest(clean.module_rules)),
        contributions=events.contributions,
        module_map=events.module_map,
        quality=events.quality["technical"],
    )
    # Kişi 2's CSV permits scalar floats. Reject nonfinite values before handing off.
    json.dumps((technical.contributions, technical.module_map), allow_nan=False, default=_utc)
    manifest = {
        "artifact_kind": ARTIFACT_KIND,
        "artifact_version": ARTIFACT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "metadata": asdict(events.metadata),
        "data_mode": data_mode,
        "source": dataset,
        "identity_provenance": report["identity_provenance"],
        "label_horizon_status": report["label_horizon_status"],
        "windows": context.quality["windows"],
        "interval": "[start,end)",
        "identity_scope": IDENTITY_SCOPE,
        "code": code,
        "rule_file_sha256": rule_hashes,
        "technical_config_hash": technical.metadata.config_hash,
    }
    tables = {
        "developers.csv": (DEVELOPERS, developers),
        "comments.csv": (COMMENTS, events.comments),
        "identity_map.csv": (IDENTITY, sha + social),
        "internal/archive_only_sha.csv": (IDENTITY, archive_only),
        "internal/comment_audit.csv": (AUDIT, audit),
        "source_comparison.csv": (COMPARISON, source_comparison(report)),
    }
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "internal").mkdir()
    export_technical_artifacts(technical, folder / "technical", data_mode=data_mode)
    for name, (columns, rows) in tables.items():
        _write_csv(folder / name, columns, rows)
    _write_json(folder / "quality_report.json", report)
    manifest["files"], _ = _inventory(_package_paths(folder, with_manifest=False))
    _write_json(folder / "manifest.json", manifest)
    digest = _sha(folder / "manifest.json")
    verify_delivery(folder, digest)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--sha-reference-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    config = load_config(args.config)
    config = replace(
        config,
        values=config.values
        | {
            "sha_reference_dir": str(args.sha_reference_dir.expanduser().resolve()),
        },
    )
    print(export_events(config, args.output_dir, data_mode="real"))


if __name__ == "__main__":
    main()

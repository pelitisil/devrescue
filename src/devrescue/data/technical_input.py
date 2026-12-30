"""Offline Person 1 delivery for the existing technical consumer."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from hashlib import file_digest, sha256
from pathlib import Path

from contracts.types import AsOfEventBundle
from devrescue.context import subtract_calendar_months
from devrescue.data.asof import prepare_social_from_raw
from devrescue.data.canonical_identity import (
    IDENTITY_POLICY,
    REFERENCE_CUTOFF,
    build_canonical_identity_dictionary,
    validate_sha_account,
)
from devrescue.data.raw_io import is_source_login, read_raw_input
from devrescue.data.sha_reference import (
    _reject_json_constant,
    _unique_object,
    load_sha_reference,
    verify_sha_reference_csv,
)
from devrescue.data.technical import resolve_technical_events
from devrescue.graphs.builders import build_snapshot

VERSION = "rxjava-sha-account-2026-12-06-v1"
REFERENCE_HASH = "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852"
PAYLOADS = (
    "identity_snapshot.json",
    "raw_commit_files.json",
    "provenance.json",
    "quality_report.json",
    "README.md",
)


def _digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify_source_manifest(root: Path):
    payload = (root / "docs/source_manifest.json").read_bytes()
    manifest = json.loads(payload)
    archive, meta = manifest["archive"], manifest["verification"]
    files = [
        (archive["local_path"], archive["size_bytes"], archive["calculated_sha256"]),
        (meta["metadata_path"], meta["metadata_size_bytes"], meta["metadata_sha256"]),
    ]
    files.extend(
        (r["local_path"], r["size_bytes"], r["sha256"]) for r in manifest["extracted_files"]
    )
    for name, size, digest in files:
        path = root / name
        if path.stat().st_size != size or _digest(path) != digest:
            raise ValueError(f"Source manifest mismatch: {name}")
    source = next(
        r["local_path"] for r in manifest["extracted_files"] if r["role"] == "primary_event_source"
    )
    return root / source, sha256(payload).hexdigest()


def _commit_key(sha):
    if not isinstance(sha, str) or re.fullmatch(r"[0-9a-f]{40}", sha) is None:
        raise ValueError("Expected a lowercase 40-character commit SHA.")
    return f"commit:{sha}"


def build_technical_identities(reference, canonical):
    """Return one technical row per SHA plus shareable conflict evidence."""
    if (
        canonical.sha_reference_version,
        canonical.sha_reference_manifest_hash,
        canonical.sha_observed_on,
    ) != (reference.version, reference.manifest_sha256, reference.observed_on):
        raise ValueError("Canonical dictionary and SHA reference provenance differ.")
    rows = {}
    conflicts = {}
    for record in reference.records:
        validate_sha_account(record)
        key = _commit_key(record.commit_sha)
        if record.identity_key != key or key in rows:
            raise ValueError(f"Invalid or duplicate SHA identity key: {key}")
        account = (
            canonical.accounts.get(record.github_user_id) if record.status == "matched" else None
        )
        status, reason, developer = "unmatched", record.reason_code, None
        if record.status == "matched":
            reason = "canonical_account_unresolved"
            if account is not None:
                status, reason = account.identity_status, account.selection_reason
                developer = account.developer_id
                if status == "conflict":
                    conflicts[key] = [
                        {
                            "reason_code": c.reason_code,
                            "github_user_ids": c.github_user_ids,
                            "logins": c.logins,
                            "social_paths": [r.source_path for r in c.social_observations],
                            "sha_sources": [
                                {
                                    "sha": r.commit_sha,
                                    "file": r.raw_response_file,
                                    "sha256": r.raw_response_sha256,
                                }
                                for r in c.sha_records
                            ],
                        }
                        for c in account.conflicts
                    ]
        rows[key] = {
            "raw_author_key": key,
            "developer_id": developer,
            "github_user_id": record.github_user_id,
            "status": status,
            "reason_code": reason,
            "identity_policy": canonical.identity_policy,
            "evidence_type": "github_commit_sha_reference",
            "evidence_id": f"sha_ref:{reference.version}:{record.commit_sha}",
            "available_at": None,
            "observed_on": reference.observed_on,
            "sha_reference_version": reference.version,
            "sha_reference_manifest_hash": reference.manifest_sha256,
        }
    return tuple(rows[key] for key in sorted(rows)), conflicts


def normalize_commit_files(raw):
    return tuple(
        {
            "commit_sha": row.commit_sha,
            "raw_author_key": _commit_key(row.commit_sha),
            "committed_at": row.committed_at,
            "raw_path": row.source_file,
            "source_path": row.source_path,
            "change_type": None,
            "previous_path": None,
        }
        for row in raw.commit_file_inputs
    )


def consume_technical_inputs(events, identities, provenance, rules, *, cutoff=REFERENCE_CUTOFF):
    if provenance["identity_provenance"].get("observed_until") is not None:
        raise ValueError("observed_until must be null for this package version.")
    excluded = set(provenance["excluded_account_keys"])
    # Withhold account attribution only. Keep the files and their rename evidence.
    result = resolve_technical_events(
        tuple(events),
        tuple(row for row in identities if row["raw_author_key"] not in excluded),
        cutoff,
        rules,
    )
    return replace(
        result,
        metadata=replace(
            result.metadata,
            source_manifest_hash=provenance["source_manifest_hash"],
            warnings=tuple(
                w for w in result.metadata.warnings if w != "caller_source_manifest_unavailable"
            ),
        ),
        quality={
            **result.quality,
            "identity_provenance": provenance["identity_provenance"],
            "source_manifest_available": True,
            "excluded_account_keys": sorted(excluded),
        },
    )


def _json_bytes(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=datetime.isoformat)
        + "\n"
    ).encode("utf-8")


def _package_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise ValueError(f"Missing package file: {path.name}") from exc


def _decode(payload: bytes, name: str, expected_type: type):
    try:
        value = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Invalid JSON in {name}: {exc}") from exc
    if not isinstance(value, expected_type):
        raise ValueError(f"Invalid JSON structure in {name}: expected {expected_type.__name__}.")
    return value


def _is_digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _read_package(folder: Path, expected_manifest_sha256: str | None):
    manifest_bytes = _package_bytes(folder / "manifest.json")
    if expected_manifest_sha256 is not None:
        if not isinstance(expected_manifest_sha256, str) or not _is_digest(
            expected_manifest_sha256.lower()
        ):
            raise ValueError("Invalid expected package manifest SHA256.")
        if sha256(manifest_bytes).hexdigest() != expected_manifest_sha256.lower():
            raise ValueError("Package manifest SHA256 differs from the independent pin.")
    manifest = _decode(manifest_bytes, "manifest.json", dict)
    files = manifest.get("files")
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 3:
        raise ValueError("Unsupported package manifest schema version.")
    if not isinstance(files, dict) or set(files) != set(PAYLOADS):
        raise ValueError("Invalid package manifest file list.")
    contents = {}
    for name in PAYLOADS:
        spec = files[name]
        if (
            not isinstance(spec, dict)
            or type(spec.get("size_bytes")) is not int
            or spec["size_bytes"] < 0
            or not _is_digest(spec.get("sha256"))
        ):
            raise ValueError(f"Invalid manifest file entry: {name}")
        payload = _package_bytes(folder / name)
        if spec != {
            "sha256": sha256(payload).hexdigest(),
            "size_bytes": len(payload),
        }:
            raise ValueError(f"Package checksum mismatch: {name}")
        if name.endswith(".json"):
            kind = list if name in {"identity_snapshot.json", "raw_commit_files.json"} else dict
            contents[name] = _decode(payload, name, kind)
    return contents


def _validate_package_provenance(provenance, quality):
    if (
        not _is_digest(provenance.get("source_manifest_hash"))
        or provenance.get("source_manifest_path") != "docs/source_manifest.json"
        or provenance.get("canonical_reference_cutoff") != REFERENCE_CUTOFF.isoformat()
    ):
        raise ValueError("Invalid source manifest provenance or canonical cutoff.")
    identity = provenance.get("identity_provenance")
    if not isinstance(identity, dict) or "observed_until" not in identity:
        raise ValueError("Missing package identity provenance or observed_until.")
    if identity["observed_until"] is not None:
        raise ValueError("observed_until must be null for this package version.")
    if (
        identity.get("identity_policy") != IDENTITY_POLICY
        or not _text(identity.get("sha_reference_version"))
        or not _is_digest(identity.get("sha_reference_manifest_hash"))
        or identity["sha_reference_manifest_hash"] == provenance["source_manifest_hash"]
    ):
        raise ValueError("Invalid package identity policy, reference version or manifest hash.")
    day = identity.get("sha_observed_on")
    try:
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError as exc:
        raise ValueError("Invalid package SHA observation date.") from exc
    if quality.get("identity_provenance") != identity:
        raise ValueError("Quality report and package identity provenance differ.")
    warnings = quality.get("warnings")
    if not isinstance(warnings, list) or "rxjava_pr_comment_coverage_unverified" not in warnings:
        raise ValueError("Missing RxJava coverage warning in the quality report.")
    return {
        "identity_policy": identity["identity_policy"],
        "sha_reference_version": identity["sha_reference_version"],
        "sha_reference_manifest_hash": identity["sha_reference_manifest_hash"],
        "observed_on": day,
    }


def _validate_identity_rows(rows, expected_provenance):
    keys = set()
    for index, row in enumerate(rows):
        label = f"identity_snapshot[{index}]"
        if not isinstance(row, dict):
            raise ValueError(f"Invalid identity row at {label}.")
        key = row.get("raw_author_key")
        if not isinstance(key, str) or re.fullmatch(r"commit:[0-9a-f]{40}", key) is None:
            raise ValueError(f"Invalid SHA identity key at {label}.")
        if key in keys:
            raise ValueError(f"Duplicate SHA identity row: {key}")
        keys.add(key)
        for field, expected in expected_provenance.items():
            if row.get(field) != expected:
                raise ValueError(f"Identity provenance mismatch for {field} at {label}.")
        if (
            "available_at" not in row
            or row["available_at"] is not None
            or row.get("evidence_type") != "github_commit_sha_reference"
            or not _text(row.get("evidence_id"))
            or not _text(row.get("reason_code"))
            or not {"developer_id", "github_user_id"} <= row.keys()
        ):
            raise ValueError(f"Invalid identity evidence fields at {label}.")
        account, developer = row["github_user_id"], row["developer_id"]
        valid_account = type(account) is int and account > 0
        status = row.get("status")
        if status == "matched_retrospective":
            if (
                not valid_account
                or not isinstance(developer, str)
                or not developer.startswith("dev:")
                or developer != developer.lower()
                or not is_source_login(developer.removeprefix("dev:"))
            ):
                raise ValueError(f"Invalid matched account or developer ID at {label}.")
        elif (
            status not in ("unmatched", "conflict")
            or developer is not None
            or (account is not None and not valid_account)
        ):
            raise ValueError(f"Invalid unresolved identity status or account at {label}.")
    return keys


def _validate_file_rows(events, identity_keys):
    paths = set()
    for index, row in enumerate(events):
        label = f"raw_commit_files[{index}]"
        if not isinstance(row, dict):
            raise ValueError(f"Invalid file event at {label}.")
        try:
            key = _commit_key(row.get("commit_sha"))
        except ValueError as exc:
            raise ValueError(f"Invalid file event commit SHA at {label}.") from exc
        if row.get("raw_author_key") != key:
            raise ValueError(f"File event SHA and raw_author_key mismatch at {label}.")
        if key not in identity_keys:
            raise ValueError(f"File event SHA has no identity row at {label}.")
        path = row.get("source_path")
        if (
            not isinstance(path, str)
            or re.fullmatch(r"\$\.commits\[[0-9]+\]\.changes\[[0-9]+\]", path) is None
            or not _text(row.get("raw_path"))
            or not {"change_type", "previous_path"} <= row.keys()
            or any(
                row[name] is not None and not _text(row[name])
                for name in ("change_type", "previous_path")
            )
        ):
            raise ValueError(f"Invalid file event path or change fields at {label}.")
        if path in paths:
            raise ValueError(f"Duplicate file event source path: {path}")
        paths.add(path)
        try:
            time = datetime.fromisoformat(row["committed_at"])
            if time.utcoffset() != timedelta(0):
                raise ValueError
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"File event committed_at must be UTC at {label}.") from exc
        row["committed_at"] = time.astimezone(UTC)


def load_technical_package(
    folder: Path,
    *,
    expected_manifest_sha256: str | None = None,
    reference_dir: Path | None = None,
    root: Path | None = None,
):
    """Require an independent package pin or compare inputs and quality with verified sources."""
    inputs, _ = _verify_package(
        folder,
        expected_manifest_sha256=expected_manifest_sha256,
        reference_dir=reference_dir,
        root=root if root is not None else Path.cwd(),
    )
    return inputs


def _verify_package(folder, *, expected_manifest_sha256, reference_dir, root):
    if expected_manifest_sha256 is None and reference_dir is None:
        raise ValueError("An independent package manifest SHA256 or source reference is required.")
    contents = _read_package(folder, expected_manifest_sha256)
    provenance, quality = contents["provenance.json"], contents["quality_report.json"]
    expected = _validate_package_provenance(provenance, quality)
    identities = tuple(contents["identity_snapshot.json"])
    events = tuple(contents["raw_commit_files.json"])
    keys = _validate_identity_rows(identities, expected)
    exclusions = provenance.get("excluded_account_keys")
    if (
        not isinstance(exclusions, list)
        or any(not isinstance(key, str) or key not in keys for key in exclusions)
        or len(set(exclusions)) != len(exclusions)
    ):
        raise ValueError("Invalid excluded account keys in the package provenance.")
    _validate_file_rows(events, keys)
    result = None
    if reference_dir is not None:
        prepared = _prepare_inputs(root, reference_dir)
        _, _, source_events, source_identities, _, source_provenance, _ = prepared
        if identities != source_identities:
            raise ValueError("Package identity rows differ from verified source SHA records.")
        if events != source_events:
            raise ValueError("Package file events differ from verified source records.")
        if provenance != source_provenance:
            raise ValueError("Package provenance differs from verified source provenance.")
        rules = json.loads((root / "config/modules/rules.json").read_bytes())
        result = consume_technical_inputs(
            source_events, source_identities, source_provenance, rules
        )
        expected_quality = _quality_report(*prepared, result)
        for field in sorted(quality.keys() | expected_quality.keys()):
            if (
                field not in quality
                or field not in expected_quality
                or (_json_bytes(quality[field]) != _json_bytes(expected_quality[field]))
            ):
                raise ValueError(f"Package quality report differs from verified results: {field}.")
    return (events, identities, provenance), result


def summarize_technical_coverage(result):
    suitable = [r for r in result.module_map if r.get("module_id") is not None]
    commits = {r["commit_sha"] for r in suitable}
    matched = {r["commit_sha"] for r in result.contributions}
    missing = defaultdict(set)
    for row in suitable:
        if row["reason_code"] in {"identity_unresolved", "identity_conflict"}:
            missing[row["module_id"]].add(row["commit_sha"])
    return {
        "scope_commits": len(commits),
        "matched_scope_commits": len(matched),
        "unmatched_scope_commits": len(
            {r["commit_sha"] for r in suitable if r["reason_code"] == "identity_unresolved"}
        ),
        "conflict_commits": len(
            {
                r["commit_sha"]
                for r in result.module_map
                if r["reason_code"] in {"identity_conflict", "conflicting_commit_metadata"}
            }
        ),
        "scope_commits_without_contributions": len(commits - matched),
        "module_missing_identity": {module: len(shas) for module, shas in sorted(missing.items())},
    }


def _measure(raw, result):
    social = prepare_social_from_raw(raw, REFERENCE_CUTOFF).social
    asof = AsOfEventBundle(
        metadata=result.metadata,
        developers=(),
        comments=tuple(
            {
                "event_id": row.event_id,
                "created_at": row.created_at,
                "commenter_id": row.commenter_id,
                "author_id": row.author_id,
            }
            for row in social.comments
        ),
        contributions=result.contributions,
        module_map=result.module_map,
        quality=result.quality,
    )
    graphs = {}
    for name, months, purpose in (
        ("H", None, "historical"),
        ("R12", 12, "technical_active"),
        ("F6", 6, "ml"),
    ):
        start = subtract_calendar_months(REFERENCE_CUTOFF, months) if months else None
        graph = build_snapshot(asof, start, REFERENCE_CUTOFF, purpose)
        graphs[name] = dict(
            social_nodes=len(graph.social_nodes),
            social_edges=len(graph.social_edges),
            technical_developers=len(graph.technical_developers),
            modules=len(graph.modules),
            technical_edges=len(graph.technical_edges),
        )
    return {
        "raw_commits": raw.observed_counts["commits"],
        **summarize_technical_coverage(result),
        "module_map_status": result.quality["status_counts"],
        "module_map_reasons": result.quality["reason_counts"],
        "excluded_at_or_after_cutoff": result.quality["excluded_at_or_after_cutoff_count"],
        "contributions": len(result.contributions),
        "graphs": graphs,
    }


def load_pinned_sha_reference(source: Path, reference_dir: Path):
    reference = load_sha_reference(
        reference_dir / "sha_identity_reference_v1.json",
        reference_dir / "manifest.json",
        source,
        expected_version=VERSION,
        expected_manifest_sha256=REFERENCE_HASH,
    )
    verify_sha_reference_csv(reference_dir / "sha_identity_reference_v1.csv", reference)
    return reference


def excluded_account_logins(dictionary, bots):
    """Use configured exact exclusions against known account aliases."""
    excluded_logins = {login.lower() for login in bots["excluded_logins"]}
    exclusions = {}
    for account in dictionary.accounts.values():
        aliases = set(account.social_logins)
        if account.sha_login:
            aliases.add(account.sha_login.lower())
        matched = excluded_logins & aliases
        if matched:
            exclusions[account.github_user_id] = min(matched)
    return exclusions


def _prepare_inputs(root: Path, reference_dir: Path):
    source, source_hash = verify_source_manifest(root)
    raw = read_raw_input(source)
    reference = load_pinned_sha_reference(source, reference_dir)
    dictionary = build_canonical_identity_dictionary(raw, reference)
    identities, conflicts = build_technical_identities(reference, dictionary)
    events = normalize_commit_files(raw)
    bots = json.loads((root / "config/bots.json").read_bytes())
    excluded_ids = excluded_account_logins(dictionary, bots)
    provenance = {
        "source_manifest_hash": source_hash,
        "source_manifest_path": "docs/source_manifest.json",
        "canonical_reference_cutoff": REFERENCE_CUTOFF.isoformat(),
        "excluded_account_keys": [
            row["raw_author_key"] for row in identities if row["github_user_id"] in excluded_ids
        ],
        "identity_provenance": {
            "identity_policy": dictionary.identity_policy,
            "observed_until": None,
            "sha_reference_version": dictionary.sha_reference_version,
            "sha_reference_manifest_hash": dictionary.sha_reference_manifest_hash,
            "sha_observed_on": dictionary.sha_observed_on,
        },
    }
    return raw, reference, events, identities, conflicts, provenance, len(dictionary.accounts)


def _quality_report(
    raw, reference, events, identities, conflicts, provenance, account_count, result
):
    """All v1 report fields are deterministic, including quality and graph summaries."""
    return {
        "warnings": sorted(
            set(result.metadata.warnings) | {"rxjava_pr_comment_coverage_unverified"}
        ),
        "raw_sha_statuses": dict(Counter(r.status for r in reference.records)),
        "identity_statuses": dict(Counter(r["status"] for r in identities)),
        "canonical_accounts": account_count,
        "raw_file_rows": raw.observed_counts["commit_file_rows"],
        "normalized_file_rows": len(events),
        "raw_file_quarantine": dict(
            Counter(r.reason for r in raw.quarantine if r.source_path.startswith("$.commits["))
        ),
        "conflict_evidence": conflicts,
        "identity_provenance": provenance["identity_provenance"],
        "technical": _measure(raw, result),
    }


def create_package(root: Path, reference_dir: Path, output: Path):
    prepared = _prepare_inputs(root, reference_dir)
    _, _, events, identities, _, provenance, _ = prepared
    source_hash = provenance["source_manifest_hash"]
    rules = json.loads((root / "config/modules/rules.json").read_bytes())
    result = consume_technical_inputs(events, identities, provenance, rules)
    quality = _quality_report(*prepared, result)
    readme = f"""# DevRescue Kişi 1 teknik giriş paketi

SNet / ReactiveX-RxJava, Zenodo 15223467. Sabit SHA politikası
`retrospective_sha_standardization`. Kesim {REFERENCE_CUTOFF.isoformat()} (hariç).

- SHA referansı {VERSION}, manifest SHA256 `{REFERENCE_HASH}`.
- Kaynak manifest SHA256 `{source_hash}`, docs/source_manifest.json ham baytları.
- {len(identities)} SHA kimlik satırı ve {len(events)} normalize dosya satırı.
- observed_until null. Arşivde RxJava PR yorumlarının kesin ve eksiksiz UTC
  kapsamını belgeleyen kaynak bulunamadı. ML negatif etiketleri üretilmedi.
- Bot/ghost için yapılandırmadaki kesin login eşleşmeleri kullanılır.
  Taslak ham yazar etiketi kimlik kanıtı olarak kullanılmaz.
- Dosya olayları kimlik dışlamasında korunur. Rename/modül çözümü Kişi 2'de kalır.
- F6 grafiği yalnız pencere duman testidir. Hedef dönem doğrulaması yapılmadı.

Depo kökünden, bu teslimatın kodu ile:

```powershell
py -3.13 -m uv run --locked python -m devrescue.data.technical_input verify "<paket-klasörü>" --expected-manifest-sha256 "<güvenilir-paket-manifest-hash>"
py -3.13 -m uv run --locked python -m devrescue.data.technical_input build "<SHA-referansı>" "<yeni-klasör>"
```

`load_technical_package(Path(...), expected_manifest_sha256=...)` bağımsız manifest hash'i,
dosya boyutlarını ve SHA256 değerlerini doğrular ve UTC
datetime olaylarını döndürür. `consume_technical_inputs(*girdi, rules)` bot hesabı
atamalarını dışarıda tutarak mevcut `resolve_technical_events` yordamını çağırır.
Bağımsız paket hash'i yerine `--reference-dir "<SHA-referansı>"` ile doğrulanmış kaynaklardan
kimlik ve dosya satırları ile kalite raporunun tamamı yeniden hesaplanabilir.
Bu kontroller tarihsel kapsamı kanıtlamaz.
"""
    payloads = dict(
        zip(
            PAYLOADS,
            (
                _json_bytes(identities),
                _json_bytes(events),
                _json_bytes(provenance),
                _json_bytes(quality),
                readme.encode("utf-8"),
            ),
            strict=True,
        )
    )
    output.mkdir()
    for name, payload in payloads.items():
        (output / name).write_bytes(payload)
    (output / "manifest.json").write_bytes(
        _json_bytes(
            {
                "schema_version": 3,
                "files": {
                    name: {"sha256": sha256(payload).hexdigest(), "size_bytes": len(payload)}
                    for name, payload in payloads.items()
                },
            }
        )
    )
    return quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("reference", type=Path)
    build.add_argument("output", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("output", type=Path)
    verify.add_argument("--expected-manifest-sha256")
    verify.add_argument("--reference-dir", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        print(json.dumps(create_package(Path.cwd(), args.reference, args.output), indent=2))
    else:
        if args.expected_manifest_sha256 is None and args.reference_dir is None:
            verify.error("Provide --expected-manifest-sha256 or --reference-dir.")
        try:
            inputs, result = _verify_package(
                args.output,
                expected_manifest_sha256=args.expected_manifest_sha256,
                reference_dir=args.reference_dir,
                root=Path.cwd(),
            )
            events, identities, provenance = inputs
            if result is None:
                rules = json.loads(Path("config/modules/rules.json").read_bytes())
                result = consume_technical_inputs(events, identities, provenance, rules)
        except (ValueError, OSError) as exc:
            verify.exit(1, f"Verification failed: {exc}\n")
        basis = "verified source comparison" if args.reference_dir else "independent manifest pin"
        print(
            f"Verified by {basis}: {len(events)} file rows, {len(identities)} identity rows, "
            f"{len(result.contributions)} contributions."
        )


if __name__ == "__main__":
    main()

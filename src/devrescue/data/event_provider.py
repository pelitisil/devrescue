"""Verified archive provider and separate, unlabelled ML target events."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

from contracts.types import SCHEMA_VERSION, AsOfEventBundle, CleanEventBundle, Metadata, Row
from devrescue.config import PATH_KEYS, ProjectConfig
from devrescue.data.account_identity import build_social_account_profile
from devrescue.data.canonical_identity import (
    IDENTITY_POLICY,
    REFERENCE_CUTOFF,
    build_canonical_identity_dictionary,
)
from devrescue.data.identity import build_identity_snapshot, collect_direct_login_evidence
from devrescue.data.quality import summarize_archive_quality, summarize_cutoff_quality
from devrescue.data.raw_io import (
    CommenterObservation,
    PullRequestOwner,
    RawComment,
    RawInput,
    RawInputError,
    RejectedRecord,
    SourceAccountId,
    read_raw_input,
)
from devrescue.data.sha_reference import ShaReferenceError
from devrescue.data.social import clean_pr_comments
from devrescue.data.technical_input import (
    build_technical_identities,
    consume_technical_inputs,
    excluded_account_logins,
    load_pinned_sha_reference,
    normalize_commit_files,
    summarize_technical_coverage,
    verify_source_manifest,
)
from devrescue.errors import ModuleNotReady

if TYPE_CHECKING:
    from contracts.types import AnalysisContext
    from devrescue.ml.splits import SplitPeriod

STRICT_POLICY = "strict_historical"
_COVERAGE_WARNING = "rxjava_pr_comment_coverage_unverified"
_CHANGES_WARNING = "technical_changes_unavailable"


class MissingShaReference(RawInputError, ModuleNotReady):
    """A missing runtime input with the existing CLI/UI readiness signal."""

    def __init__(self, detail: str):
        self.component = "load_events: sha_reference_dir"
        self.owner = "Kişi 1"
        self.error_code = "MISSING_DATA"
        # The two parent constructors expect incompatible arguments.
        Exception.__init__(self, detail)


def _digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _rules(config: ProjectConfig, key: str) -> Row:
    rules = json.loads(config.resolve(key).read_bytes())
    if not isinstance(rules, dict):
        raise ValueError(f"{key} must contain a JSON object.")
    return rules


def load_verified_events(config: ProjectConfig) -> CleanEventBundle:
    if not isinstance(config, ProjectConfig):
        raise RawInputError("INVALID_INPUT", "A ProjectConfig is required.")
    policy = config.values.get("identity_policy", IDENTITY_POLICY)
    if policy not in (STRICT_POLICY, IDENTITY_POLICY):
        raise RawInputError("INVALID_INPUT", "Unsupported identity_policy.")
    if policy == IDENTITY_POLICY and not (
        isinstance(config.values.get("sha_reference_dir"), str)
        and config.values["sha_reference_dir"].strip()
    ):
        raise MissingShaReference("Configure sha_reference_dir for retrospective identity.")
    try:
        cutoff = config.cutoff
        if config.values.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("Unsupported configuration schema version.")
        source, manifest_hash = verify_source_manifest(config.root)
        if config.resolve("raw_data_path") != source.resolve():
            raise ValueError("Configured raw_data_path differs from the verified manifest source.")
        raw = read_raw_input(source)
        modules = _rules(config, "module_rules_path")
        bots = _rules(config, "bot_rules_path")
        identity_rules = _rules(config, "identity_rules_path")
        if not isinstance(bots.get("excluded_logins"), list) or any(
            not isinstance(login, str) for login in bots["excluded_logins"]
        ):
            raise ValueError("Bot rules require an excluded_logins string list.")
        if (
            identity_rules.get("allow_name_only_matching") is not False
            or identity_rules.get("require_evidence") is not True
            or identity_rules.get("respect_available_at") is not True
            or identity_rules.get("manual_overrides") != []
        ):
            raise ValueError("Unapproved identity rules are not supported by this provider.")
        events = normalize_commit_files(raw)
        identity_map = ()
        conflicts = {}
        canonical = {}
        exclusions = {}
        provenance = dict(
            identity_policy=policy,
            sha_reference_version=None,
            sha_reference_manifest_hash=None,
            sha_observed_on=None,
            observed_until=None,
        )
        if policy == IDENTITY_POLICY:
            reference = load_pinned_sha_reference(source, config.resolve("sha_reference_dir"))
            dictionary = build_canonical_identity_dictionary(raw, reference)
            identity_map, conflicts = build_technical_identities(reference, dictionary)
            canonical = {uid: account.developer_id for uid, account in dictionary.accounts.items()}
            exclusions = excluded_account_logins(dictionary, bots)
            provenance.update(
                sha_reference_version=reference.version,
                sha_reference_manifest_hash=reference.manifest_sha256,
                sha_observed_on=reference.observed_on,
            )
    except RawInputError:
        raise
    except ShaReferenceError as exc:
        if exc.error_code == "missing_file":
            raise MissingShaReference(str(exc)) from exc
        raise RawInputError("SCHEMA_MISMATCH", str(exc)) from exc
    except FileNotFoundError as exc:
        raise RawInputError("MISSING_DATA", str(exc)) from exc
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise RawInputError("INVALID_INPUT", str(exc)) from exc

    archive = summarize_archive_quality(raw, collect_direct_login_evidence(raw))
    archive.update(
        canonical_accounts=len(canonical),
        canonical_reference_cutoff=REFERENCE_CUTOFF.isoformat()
        if policy == IDENTITY_POLICY
        else None,
        technical_identity_statuses=dict(Counter(row["status"] for row in identity_map)),
        technical_identity_conflicts=conflicts,
        quarantined_rows=tuple(asdict(row) for row in raw.quarantine),
    )
    config_hash = _digest(
        {
            "settings": {
                k: v
                for k, v in config.values.items()
                if k not in {*PATH_KEYS, "project_root", "sha_reference_dir"}
            }
            | {"identity_policy": policy},
            "modules": modules,
            "bots": bots,
            "identity": identity_rules,
        }
    )
    run_id = _digest([manifest_hash, config_hash, provenance])
    warnings = (_COVERAGE_WARNING,)
    if not raw.technical_input_supported:
        warnings += (_CHANGES_WARNING,)
    return CleanEventBundle(
        metadata=Metadata(
            run_id=f"archive:{run_id}",
            source_manifest_hash=manifest_hash,
            config_hash=config_hash,
            analysis_cutoff=cutoff,
            purpose="archive",
            status="partial" if raw.technical_input_supported else "unsupported",
            warnings=warnings,
        ),
        raw_comments=tuple(asdict(row) for row in raw.comments),
        raw_commit_files=events,
        identity_map=identity_map,
        module_rules=modules,
        quality={
            "archive": archive,
            "identity_provenance": provenance,
            "label_horizon_status": "INCOMPLETE_HORIZON",
            # Private in-memory state for subsequent social cuts. No email or technical row copies.
            "_social_inputs": {
                "source": raw.source.name,
                "owners": tuple(asdict(row) for row in raw.pr_owners),
                "commenters": tuple(asdict(row) for row in raw.commenters),
                "canonical": canonical,
                "excluded_accounts": exclusions,
                "bot_logins": tuple(
                    sorted({login.lower() for login in bots["excluded_logins"]} - {"ghost"})
                ),
            },
        },
    )


def _cutoff(clean: CleanEventBundle, instant: datetime) -> datetime:
    if not isinstance(clean, CleanEventBundle) or clean.metadata.schema_version != SCHEMA_VERSION:
        raise RawInputError("SCHEMA_MISMATCH", "Expected a schema-3 CleanEventBundle.")
    if not isinstance(instant, datetime) or instant.utcoffset() != timedelta(0):
        raise RawInputError("INVALID_INPUT", "Cutoff must be a timezone-aware UTC datetime.")
    # A source without usable changes can still supply verified social history.
    social_only = (
        clean.metadata.status == "unsupported"
        and _CHANGES_WARNING in clean.metadata.warnings
        and not clean.raw_commit_files
    )
    if "_social_inputs" not in clean.quality or (
        clean.metadata.status not in ("ok", "partial") and not social_only
    ):
        raise RawInputError("SCHEMA_MISMATCH", "Bundle lacks verified social source inputs.")
    return instant.astimezone(UTC)


def _profile_rows(rows, cls):
    return tuple(
        cls(
            **(
                row
                | {
                    "github_account_id": SourceAccountId(**row["github_account_id"])
                    if row["github_account_id"] is not None
                    else None,
                }
            )
        )
        for row in rows
    )


def _raw_social_inputs(clean):
    inputs = clean.quality["_social_inputs"]
    archive = clean.quality["archive"]
    return RawInput(
        source=Path(inputs["source"]),
        comments=tuple(RawComment(**row) for row in clean.raw_comments),
        commit_file_inputs=(),
        pr_commit_links=(),
        observed_counts=archive["observed_counts"],
        quarantine=tuple(RejectedRecord(**row) for row in archive["quarantined_rows"]),
        pr_owners=_profile_rows(inputs["owners"], PullRequestOwner),
        commenters=_profile_rows(inputs["commenters"], CommenterObservation),
    )


@dataclass(frozen=True)
class _SocialResolution:
    """Only canonical_id identifies a verified account. The cleaner also needs exclusions."""

    canonical_id: str | None = None
    reason: str | None = None
    excluded_login: str | None = None
    login_only: str | None = None

    @property
    def endpoint(self) -> str | None:
        if self.excluded_login:
            return f"dev:{self.excluded_login}"
        return self.canonical_id or self.login_only


def _canonical_resolver(raw, snapshot, inputs):
    """Share the cutoff-local resolution decisions with the internal evidence audit."""
    strict = {r.raw_author_key: r.developer_id for r in snapshot.resolutions}
    canonical = inputs["canonical"]
    excluded = inputs["excluded_accounts"]
    reserved = {
        developer.removeprefix("dev:"): uid
        for uid, developer in canonical.items()
        if developer is not None
    }
    profile = build_social_account_profile(raw, cutoff=snapshot.cutoff)
    claims = defaultdict(lambda: defaultdict(set))
    for row in profile.observations:
        if row.normalized_login is not None and row.github_account_id is not None:
            claims[row.normalized_login][row.github_account_id].add(row.source_path)
    conflicts = {}
    for login, accounts in sorted(claims.items()):
        canonical_owner = reserved.get(login)
        ids = set(accounts)
        if canonical_owner is not None:
            ids.add(canonical_owner)
        if len(ids) > 1:
            conflicts[login] = {
                "reason_code": "login_account_conflict",
                "github_user_ids": tuple(sorted(ids)),
                "source_paths_by_account": {
                    uid: tuple(sorted(paths)) for uid, paths in sorted(accounts.items())
                },
                "reserved_github_user_id": canonical_owner,
            }

    def resolve(observation, key, id_path):
        fallback = strict.get(key.lower())
        if fallback is None or observation is None or observation.created_at >= snapshot.cutoff:
            return _SocialResolution()
        if observation.raw_author_key.lower() != key.lower():
            return _SocialResolution()
        login = fallback.removeprefix("dev:")
        if login in conflicts:
            return _SocialResolution(reason="login_account_conflict")
        account = observation.github_account_id
        if (
            account is not None
            and account.status == "valid"
            and account.source_path == id_path
            and type(account.value) is int
            and account.value > 0
        ):
            if account.value in canonical:
                developer = canonical[account.value]
                return _SocialResolution(
                    canonical_id=developer,
                    reason="canonical_account_unresolved" if developer is None else None,
                    excluded_login=excluded.get(account.value),
                )
            # A later login can be an event endpoint without belonging to fixed H(C).
            return _SocialResolution(login_only=fallback)
        if login in reserved or login in claims:
            return _SocialResolution(reason="unverified_login_account_link")
        return _SocialResolution(login_only=fallback)

    return resolve, conflicts


def _canonical_endpoints(raw, snapshot, inputs):
    resolve, conflicts = _canonical_resolver(raw, snapshot, inputs)
    owners = {r.source_path: r for r in raw.pr_owners}
    commenters = {r.source_path: r for r in raw.commenters}
    endpoints = {}
    rejection_reasons = {}
    for row in raw.comments:
        if row.created_at >= snapshot.cutoff:
            continue
        owner_path = row.source_path.rsplit(".comments[", 1)[0] + ".created_by"
        commenter = resolve(
            commenters.get(row.source_path), row.raw_commenter_key, f"{row.source_path}.author.id"
        )
        author = resolve(owners.get(owner_path), row.raw_author_key, f"{owner_path}.id")
        endpoints[row.source_path] = commenter.endpoint, author.endpoint
        if commenter.reason:
            rejection_reasons[row.source_path, "unresolved_commenter"] = commenter.reason
        if author.reason:
            rejection_reasons[row.source_path, "unresolved_author"] = author.reason
    return endpoints, rejection_reasons, conflicts


def _social_at(clean, cutoff):
    raw = _raw_social_inputs(clean)
    snapshot = build_identity_snapshot(collect_direct_login_evidence(raw), cutoff)
    policy = clean.quality["identity_provenance"]["identity_policy"]
    conflicts = {}
    if policy == STRICT_POLICY:
        social = clean_pr_comments(raw, snapshot)
    elif policy == IDENTITY_POLICY:
        inputs = clean.quality["_social_inputs"]
        endpoints, rejection_reasons, conflicts = _canonical_endpoints(raw, snapshot, inputs)
        social = clean_pr_comments(
            raw,
            snapshot,
            endpoint_overrides=endpoints,
            bots=frozenset(inputs["bot_logins"]),
        )
        social = replace(
            social,
            exclusions=tuple(
                replace(
                    row,
                    source_reason=rejection_reasons.get(
                        (row.source_path, row.reason), row.source_reason
                    ),
                )
                for row in social.exclusions
            ),
        )
    else:
        raise RawInputError("SCHEMA_MISMATCH", "Unsupported bundle identity policy.")
    return raw, snapshot, social, conflicts


def build_events_at(clean: CleanEventBundle, cutoff: datetime) -> AsOfEventBundle:
    cutoff = _cutoff(clean, cutoff)
    raw, snapshot, social, conflicts = _social_at(clean, cutoff)
    reconciliation = summarize_cutoff_quality(snapshot, social, raw)
    if conflicts:
        reconciliation.cutoff_quality["identity"]["login_account_conflicts"] = conflicts
    provenance = deepcopy(clean.quality["identity_provenance"])
    excluded = clean.quality["_social_inputs"]["excluded_accounts"]
    policy = provenance["identity_policy"]
    if any(row.get("identity_policy", STRICT_POLICY) != policy for row in clean.identity_map):
        raise RawInputError("SCHEMA_MISMATCH", "Bundle contains mixed identity policies.")
    scoped_ids = {
        row["raw_author_key"] for row in clean.raw_commit_files if row["committed_at"] < cutoff
    }
    technical = consume_technical_inputs(
        clean.raw_commit_files,
        tuple(row for row in clean.identity_map if row["raw_author_key"] in scoped_ids),
        {
            "excluded_account_keys": [
                row["raw_author_key"]
                for row in clean.identity_map
                if row["raw_author_key"] in scoped_ids and row.get("github_user_id") in excluded
            ],
            "identity_provenance": provenance,
            "source_manifest_hash": clean.metadata.source_manifest_hash,
        },
        clean.module_rules,
        cutoff=cutoff,
    )
    social_ids = {uid for row in social.comments for uid in (row.commenter_id, row.author_id)}
    technical_ids = {row["developer_id"] for row in technical.contributions}
    developers = tuple(
        {
            "developer_id": uid,
            "has_social": uid in social_ids,
            "has_technical": uid in technical_ids,
        }
        for uid in sorted(social_ids | technical_ids)
    )
    warnings = set(clean.metadata.warnings) | set(technical.metadata.warnings) | {_COVERAGE_WARNING}
    technical_quality = technical.quality | summarize_technical_coverage(technical)
    if clean.metadata.status == "unsupported":
        technical_quality.update(coverage_complete=False, deletion_validation_complete=False)
    return AsOfEventBundle(
        metadata=replace(
            clean.metadata,
            analysis_cutoff=cutoff,
            purpose="historical",
            status="unsupported" if clean.metadata.status == "unsupported" else "partial",
            run_id=f"asof:{_digest([clean.metadata.run_id, cutoff.isoformat()])}",
            warnings=tuple(sorted(warnings)),
        ),
        developers=developers,
        comments=tuple(asdict(row) for row in social.comments),
        contributions=technical.contributions,
        module_map=technical.module_map,
        quality={
            "archive": deepcopy(clean.quality["archive"]),
            "cutoff": reconciliation.cutoff_quality,
            "archive_comment_reconciliation": reconciliation.reconciliation,
            "social_quarantine": tuple(
                asdict(row) for row in social.quarantine if row.reason != "raw_quarantine"
            ),
            "technical": technical_quality,
            "identity_provenance": provenance,
            "label_horizon_status": "INCOMPLETE_HORIZON",
        },
    )


@dataclass(frozen=True)
class MlEventInputs:
    """Observed events and historical graphs, with an explicitly unverified label horizon."""

    context: AnalysisContext
    target_comments: tuple[Row, ...]
    observed_until: datetime | None
    horizon_status: str


def get_target_comments(
    clean_events: CleanEventBundle, cutoff: datetime, label_end: datetime
) -> tuple[Row, ...]:
    """Observed clean comments in [cutoff, label_end), separate from feature inputs."""
    start, end = _cutoff(clean_events, cutoff), _cutoff(clean_events, label_end)
    if start >= end:
        raise RawInputError("INVALID_INPUT", "cutoff must precede label_end.")
    _, _, social, _ = _social_at(clean_events, end)
    return tuple(asdict(row) for row in social.comments if start <= row.created_at)


def prepare_ml_event_inputs(clean_events: CleanEventBundle, period: SplitPeriod) -> MlEventInputs:
    """Prepare feature graphs and observed targets without supplying an unverified PreparedSplit."""
    from devrescue.context import build_analysis_context_from_asof, subtract_calendar_months

    cutoff = _cutoff(clean_events, period.cutoff)
    if _cutoff(clean_events, period.feature_start) != subtract_calendar_months(cutoff, 6):
        raise RawInputError("INVALID_INPUT", "Feature window must start six months before cutoff.")
    targets = get_target_comments(clean_events, cutoff, period.label_end)
    context = build_analysis_context_from_asof(build_events_at(clean_events, cutoff), cutoff, {})
    return MlEventInputs(context, targets, None, "INCOMPLETE_HORIZON")

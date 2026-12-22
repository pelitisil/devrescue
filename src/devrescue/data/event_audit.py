"""Historical event delivery checks and aggregate quality, without new matching rules."""

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta

from contracts.types import AsOfEventBundle, CleanEventBundle, GraphSnapshot, Row
from devrescue.data.canonical_identity import IDENTITY_POLICY
from devrescue.data.event_provider import _canonical_resolver, _social_at
from devrescue.data.identity import collect_direct_login_evidence
from devrescue.data.raw_io import is_source_login
from devrescue.data.technical_input import _validate_identity_rows


def developer_rows(events: AsOfEventBundle, excluded: set[str]) -> list[Row]:
    """First participation of either comment endpoint or a contributing developer."""
    first = {}
    cutoff = events.metadata.analysis_cutoff

    def observe(uid, instant):
        if (
            not isinstance(uid, str)
            or not uid.startswith("dev:")
            or uid != uid.lower()
            or not is_source_login(uid[4:])
            or uid[4:] in excluded
        ):
            raise ValueError("Invalid or excluded developer.")
        if (
            not isinstance(instant, datetime)
            or instant.utcoffset() != timedelta(0)
            or instant >= cutoff
        ):
            raise ValueError("Expected a UTC event strictly before cutoff.")
        first[uid] = min(first.get(uid, instant), instant)

    for comment in events.comments:
        if comment["comment_kind"] != "issue_comment" or not comment["pr_id"]:
            raise ValueError("Expected a PR issue comment.")
        for key in ("commenter_id", "author_id"):
            observe(comment[key], comment["created_at"])
    for contribution in events.contributions:
        observe(contribution["developer_id"], contribution["committed_at"])
    if len(first) != len(events.developers) or first.keys() != {
        row["developer_id"] for row in events.developers
    }:
        raise ValueError("Developer universe differs from historical event endpoints.")
    return [
        dict(developer_id=uid, login=uid[4:], display_name=None, first_seen_at=first[uid])
        for uid in sorted(first)
    ]


def sha_evidence(clean: CleanEventBundle, events: AsOfEventBundle):
    """Partition the verified reference by the provider's pre-cutoff file keys."""
    provenance = events.quality["identity_provenance"]
    keys = _validate_identity_rows(
        clean.identity_map,
        {
            "identity_policy": provenance["identity_policy"],
            "sha_reference_version": provenance["sha_reference_version"],
            "sha_reference_manifest_hash": provenance["sha_reference_manifest_hash"],
            "observed_on": provenance["sha_observed_on"],
        },
    )
    scoped = {
        row["raw_author_key"]
        for row in clean.raw_commit_files
        if row["committed_at"] < events.metadata.analysis_cutoff
    }
    if not scoped <= keys:
        raise ValueError("Missing SHA evidence for historical files.")
    history, archive_only = [], []
    canonical = clean.quality["_social_inputs"]["canonical"]
    for row in clean.identity_map:
        key = row["raw_author_key"]
        if row["developer_id"] and canonical.get(row["github_user_id"]) != row["developer_id"]:
            raise ValueError("SHA identity differs from the canonical account.")
        target = history if key in scoped else archive_only
        target.append(
            row | {"source_path": f"sha_identity_reference_v1.json#records[identity_key={key}]"}
        )
    matched = {r["raw_author_key"]: r["developer_id"] for r in history}
    for row in events.contributions:
        if matched.get("commit:" + row["commit_sha"]) != row["developer_id"]:
            raise ValueError("Contribution differs from its SHA identity.")
    return history, archive_only


def social_audit(clean: CleanEventBundle, events: AsOfEventBundle):
    """Retrieve evidence and exclusions omitted from the shared bundle, using V3 decisions."""
    if clean.quality["identity_provenance"]["identity_policy"] != IDENTITY_POLICY:
        raise ValueError("Social account audit requires retrospective SHA standardization.")
    cutoff = events.metadata.analysis_cutoff
    raw, snapshot, social, _ = _social_at(clean, cutoff)
    if tuple(asdict(row) for row in social.comments) != events.comments:
        raise ValueError("Comment audit differs from the as-of output.")
    audit = [
        dict(source_path=row.source_path, event_id=row.event_id, reason="kept", source_reason=None)
        for row in social.comments
    ]
    for row in social.exclusions:
        audit.append(
            dict(
                source_path=row.source_path,
                event_id=f"issue_comment:{row.source_comment_id}"
                if row.source_comment_id
                else None,
                reason=row.reason,
                source_reason=row.source_reason,
            )
        )
    if len(audit) != events.quality["archive_comment_reconciliation"]["raw_comment_rows"]:
        raise ValueError("Comment rows do not reconcile.")

    resolve, _ = _canonical_resolver(raw, snapshot, clean.quality["_social_inputs"])
    observations = {r.source_path: r for r in (*raw.pr_owners, *raw.commenters)}
    rejected = {r.source_path: r.reason for r in snapshot.rejected}
    evidence = []
    for item in collect_direct_login_evidence(raw):
        if item.available_at is None or item.available_at >= cutoff:
            continue
        path = item.source_path
        observation = observations[path]
        id_path = path + (".id" if path.endswith(".created_by") else ".author.id")
        decision = resolve(observation, item.raw_author_key, id_path)
        developer, reason = decision.canonical_id, decision.reason
        if path in rejected:
            developer, reason = None, rejected[path]
        elif developer and decision.excluded_login:
            reason = (
                "direct_login_excluded_ghost"
                if decision.excluded_login == "ghost"
                else "direct_login_excluded_bot"
            )
        elif decision.login_only:
            reason = "unverified_login_account_link"
        status = "verified"
        if developer is None:
            status = (
                "conflict"
                if reason
                in {
                    "login_account_conflict",
                    "conflicting_evidence_id",
                    "canonical_account_unresolved",
                }
                else "unmatched"
            )
        account = observation.github_account_id
        evidence.append(
            dict(
                raw_author_key=item.raw_author_key.lower(),
                developer_id=developer,
                evidence_type=item.evidence_type,
                evidence_id=item.evidence_id,
                available_at=item.available_at,
                status=status,
                github_user_id=account.value if account and account.status == "valid" else None,
                identity_policy=events.quality["identity_provenance"]["identity_policy"],
                reason_code=reason or ("direct_login" if developer else "unresolved_login"),
                source_path=path,
            )
        )
    return evidence, sorted(audit, key=lambda r: r["source_path"])


def graph_summary(graph: GraphSnapshot) -> Row:
    social = set(graph.social_nodes)
    technical = set(graph.technical_developers)
    return dict(
        purpose=graph.metadata.purpose,
        window_start=graph.metadata.window_start,
        window_end=graph.metadata.window_end,
        social_nodes=len(social),
        social_edges=len(graph.social_edges),
        technical_developers=len(technical),
        modules=len(graph.modules),
        technical_edges=len(graph.technical_edges),
        **(
            {"shared_developers": len(social & technical), "developers": len(social | technical)}
            if graph.metadata.purpose == "historical"
            else {}
        ),
    )


def quality_report(
    events: AsOfEventBundle,
    graphs: Row,
    social: list[Row],
    sha: list[Row],
    archive_only: list[Row],
    data_mode: str,
) -> Row:
    quality = events.quality
    archive = quality["archive"]
    cutoff = quality["cutoff"]
    identity = cutoff["identity"]
    tech = quality["technical"]
    if (
        len(events.contributions) != tech["contribution_count"]
        or len(events.module_map) != tech["asof_file_row_count"]
        or Counter(r["status"] for r in events.module_map) != tech["status_counts"]
        or len(events.comments) != cutoff["social"]["clean_comments"]
    ):
        raise ValueError("Historical quality counts do not reconcile.")

    def statuses(rows):
        counts = Counter(r["status"] for r in rows)
        return {key: counts[key] for key in ("matched_retrospective", "unmatched", "conflict")}

    return {
        "metadata": asdict(events.metadata),
        "data_mode": data_mode,
        "identity_provenance": quality["identity_provenance"],
        "label_horizon_status": quality["label_horizon_status"],
        "archive": {
            **{
                k: archive[k]
                for k in (
                    "raw_status",
                    "observed_counts",
                    "raw_rejections_by_reason",
                    "undated_identity_rejections_by_reason",
                    "canonical_accounts",
                    "canonical_reference_cutoff",
                )
            },
            "raw_quarantine_count": len(archive["quarantined_rows"]),
            "normalized_file_events": tech["input_file_row_count"],
            "sha_records": len(sha) + len(archive_only),
            "technical_identity_statuses": statuses(sha + archive_only),
            "sha_without_pre_cutoff_files": len(archive_only),
        },
        "archive_comment_reconciliation": quality["archive_comment_reconciliation"],
        "cutoff": {
            "cutoff": cutoff["cutoff"],
            "social": cutoff["social"],
            "identity": {
                **{
                    k: identity[k]
                    for k in ("linked_keys", "conflicted_keys", "rejections_by_reason")
                },
                "login_account_conflicts": len(identity.get("login_account_conflicts", {})),
                "social_evidence_statuses": dict(Counter(r["status"] for r in social)),
                "technical_identity_statuses": statuses(sha),
                "sha_records": len(sha),
            },
        },
        "technical": {
            k: tech[k]
            for k in (
                "asof_file_row_count",
                "excluded_at_or_after_cutoff_count",
                "status_counts",
                "reason_counts",
                "contribution_count",
                "deduplicated_file_row_count",
                "scope_commits",
                "matched_scope_commits",
                "unmatched_scope_commits",
                "conflict_commits",
                "scope_commits_without_contributions",
                "module_missing_identity",
                "unknown_change_type_file_row_count",
                "coverage_complete",
                "deletion_validation_complete",
            )
        },
        "graphs": graphs,
        "technical_report": "technical/quality_report.json",
        "technical_manifest": "technical/technical_artifacts.json",
        "source_comparison": "source_comparison.csv",
        "limitations": [
            "SHA gözlemi tarihsel kullanılabilirlik kanıtı değildir.",
            "Yorum kapsamı doğrulanmadı. Kesin negatif etiket üretilemez.",
            "Çözülemeyen katkılar sıfır etkinlik kanıtı değildir.",
        ],
    }


def source_comparison(report: Row) -> list[Row]:
    counts = report["archive"]["observed_counts"]
    graph = report["graphs"]["H"]
    tech = report["technical"]
    rows = []

    def add(metric, reference, current, comparability, reason):
        rows.append(
            dict(
                metric=metric,
                reference=reference,
                current=current,
                difference=current - reference if isinstance(reference, int) else None,
                comparability=comparability,
                reason=reason,
                source="Ortak PRD 1.3 §3 (kaynak rapordan aktarım)",
            )
        )

    for key, value in (("commits", 3015), ("pull_requests", 1469), ("pr_comments", 5645)):
        add(key, value, counts[key], "count", "Arşivdeki ham koleksiyon satırları.")
    add(
        "clean_comments",
        2409,
        report["cutoff"]["social"]["clean_comments"],
        "count",
        "Kesim öncesi temiz PR yorumları. Resmî review hariç.",
    )
    add("social_nodes", 167, graph["social_nodes"], "count", "Temiz yorumların iki ucu.")
    add(
        "social_edges",
        404,
        graph["social_edges"],
        "count",
        "Yorumcudan PR yazarına tekil yönlü çiftler.",
    )
    for key, value, reason in (
        ("technical_developers", 95, "Yalnız eşlenen SHA ve çözülen modül katkıcıları."),
        ("modules", 56, "Paket ve alt proje kuralları. Eşit sayı aynı modül kümesini kanıtlamaz."),
        (
            "technical_edges",
            393,
            "Geliştirici ve modül çiftleri. Belirsiz yol ve rename kayıtları dışarıda.",
        ),
        ("shared_developers", 91, "H sosyal ve teknik kümelerinin kanonik kimliklerle kesişimi."),
    ):
        add(key, value, graph[key], "limited", reason)
    add(
        "commit_matching",
        "2480/2487",
        f"{tech['matched_scope_commits']}/{tech['scope_commits']}",
        "different_scope",
        "Kaynak kod eşleşmesi ile modülü bilinen commitlerden katkı üretenlerin paydaları farklı. Doğrudan fark hesaplanmaz.",
    )
    return rows

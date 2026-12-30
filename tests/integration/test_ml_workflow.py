import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from contracts.types import (
    FEATURE_COLUMNS,
    SCHEMA_VERSION,
    AnalysisContext,
    AsOfEventBundle,
    Metadata,
)
from devrescue.config import load_config
from devrescue.graphs.builders import build_snapshot
from devrescue.ml.artifacts import load_model_bundle
from devrescue.ml.dataset import PreparedSplit, assemble_temporal_dataset
from devrescue.ml.features import compute_pair_features
from devrescue.ml.scoring import score_pairs
from devrescue.ml.splits import validate_split_spec
from devrescue.ml.training import train_and_evaluate

UTC = timezone.utc
SYNTHETIC_IDENTITY_PROVENANCE = {
    "identity_policy": "strict_historical",
    "sha_reference_version": None,
    "sha_reference_manifest_hash": None,
    "sha_observed_on": None,
}
OBSERVED_UNTIL = datetime(2015, 7, 1, tzinfo=UTC)
INFERENCE_CUTOFF = datetime(2016, 1, 1, tzinfo=UTC)
INFERENCE_F6_START = datetime(2015, 7, 1, tzinfo=UTC)
INFERENCE_R12_START = datetime(2015, 1, 1, tzinfo=UTC)
DEVELOPERS = ("dev:a", "dev:b", "dev:c", "dev:d")
MODULES_BY_DEVELOPER = {
    "dev:a": ("module:core", "module:shared"),
    "dev:b": ("module:core",),
    "dev:c": ("module:shared", "module:ui"),
    "dev:d": ("module:docs",),
}
FIRST_LINKS = {
    "train_a": ("dev:a", "dev:b"),
    "train_b": ("dev:a", "dev:d"),
    "validation": ("dev:b", "dev:d"),
    "test": ("dev:b", "dev:c"),
}
EXPECTED_CANDIDATES = {
    "train_a": (
        ("dev:a", "dev:b"),
        ("dev:a", "dev:d"),
        ("dev:b", "dev:c"),
        ("dev:b", "dev:d"),
        ("dev:c", "dev:d"),
    ),
    "train_b": (
        ("dev:a", "dev:d"),
        ("dev:b", "dev:c"),
        ("dev:b", "dev:d"),
        ("dev:c", "dev:d"),
    ),
    "validation": (
        ("dev:b", "dev:c"),
        ("dev:b", "dev:d"),
        ("dev:c", "dev:d"),
    ),
    "test": (
        ("dev:b", "dev:c"),
        ("dev:c", "dev:d"),
    ),
}


def _comment(event_id, commenter, author, created_at):
    return {
        "event_id": event_id,
        "commenter_id": commenter,
        "author_id": author,
        "created_at": created_at,
    }


def _contribution(sha, developer, module, committed_at):
    return {
        "commit_sha": sha,
        "developer_id": developer,
        "module_id": module,
        "committed_at": committed_at,
        "has_main": True,
        "has_test": False,
    }


def _event_history(periods):
    comments = [
        _comment(
            "seed-ac",
            "dev:a",
            "dev:c",
            datetime(2013, 1, 2, tzinfo=UTC),
        )
    ]
    for period in periods:
        u, v = FIRST_LINKS[period.name]
        comments.append(
            _comment(
                f"first-link-{period.name}",
                u,
                v,
                period.cutoff + timedelta(days=7),
            )
        )

    feature_starts = {
        *(period.feature_start for period in periods),
        INFERENCE_R12_START,
        INFERENCE_F6_START,
    }
    contributions = []
    for feature_start in sorted(feature_starts):
        for developer in DEVELOPERS:
            for module in MODULES_BY_DEVELOPER[developer]:
                sha = (
                    f"synthetic-{developer}-{feature_start:%Y%m%d}-"
                    f"{module}"
                )
                contributions.append(
                    _contribution(sha, developer, module, feature_start)
                )
    return tuple(comments), tuple(contributions)


def _asof_bundle(comments, contributions, cutoff):
    visible_comments = tuple(row for row in comments if row["created_at"] < cutoff)
    visible_contributions = tuple(
        row for row in contributions if row["committed_at"] < cutoff
    )
    visible_developers = {
        row["developer_id"] for row in visible_contributions
    }
    for row in visible_comments:
        visible_developers.update((row["commenter_id"], row["author_id"]))

    return AsOfEventBundle(
        metadata=Metadata(
            run_id=f"synthetic-asof-{cutoff:%Y%m%d}",
            source_manifest_hash="synthetic-fixed-identity-map",
            config_hash="synthetic-prepared-splits",
            analysis_cutoff=cutoff,
            purpose="asof",
            status="ok",
        ),
        developers=tuple(
            {"developer_id": developer}
            for developer in sorted(visible_developers)
        ),
        comments=visible_comments,
        contributions=visible_contributions,
        module_map=(),
        quality={"synthetic_history_only": True},
    )


def _temporary_project(tmp_path, repository_config):
    root = tmp_path / "project"
    config_directory = root / "config"
    config_directory.mkdir(parents=True)
    (config_directory / "ml.json").write_text(
        json.dumps(repository_config["ml"]),
        encoding="utf-8",
    )
    (config_directory / "splits.json").write_text(
        json.dumps(repository_config["splits"]),
        encoding="utf-8",
    )
    values = {
        "project_root": "..",
        "schema_version": SCHEMA_VERSION,
        "risk_months": 12,
        "feature_months": 6,
        "seed": 42,
        "max_recommendations": 3,
        "analysis_cutoff": "2016-01-01T00:00:00Z",
        "raw_data_path": "data/synthetic.json",
        "artifact_dir": "artifacts",
        "bot_rules_path": "config/bots.yml",
        "identity_rules_path": "config/identity.yml",
        "module_rules_path": "config/modules.yml",
        "model_path": "artifacts/evaluation_model.joblib",
        "splits_path": "config/splits.json",
        "score_weights": {"social": 0.50, "technical": 0.30, "risk": 0.20},
    }
    project_config_path = config_directory / "project.json"
    project_config_path.write_text(json.dumps(values), encoding="utf-8")
    return load_config(project_config_path)


def test_prepared_graph_dataset_training_artifact_reload_and_scoring(tmp_path):
    repository_config = Path(__file__).resolve().parents[2] / "config"
    split_spec = json.loads((repository_config / "splits.json").read_text(encoding="utf-8"))
    ml_config = json.loads((repository_config / "ml.json").read_text(encoding="utf-8"))
    periods = validate_split_spec(split_spec)
    comments, contributions = _event_history(periods)

    prepared_splits = {}
    for period in periods:
        asof = _asof_bundle(comments, contributions, period.cutoff)
        historical = build_snapshot(asof, None, period.cutoff, "historical")
        ml_snapshot = build_snapshot(
            asof,
            period.feature_start,
            period.cutoff,
            "ml",
        )
        history_social_pairs = frozenset(
            tuple(sorted((edge["src"], edge["dst"])))
            for edge in historical.social_edges
        )
        target_comments = tuple(
            row
            for row in comments
            if period.cutoff <= row["created_at"] < period.label_end
        )
        prepared_splits[period.name] = PreparedSplit(
            snapshot=ml_snapshot,
            history_social_pairs=history_social_pairs,
            comments=target_comments,
            observed_until=OBSERVED_UNTIL,
        )

    dataset = assemble_temporal_dataset(split_spec, prepared_splits)
    dataset.quality["identity_provenance"] = dict(SYNTHETIC_IDENTITY_PROVENANCE)
    expected_labels = {
        "train_a": (1, 0, 0, 0, 0),
        "train_b": (1, 0, 0, 0),
        "validation": (0, 1, 0),
        "test": (1, 0),
    }
    expected_rows = [
        (period.name, period.cutoff.isoformat().replace("+00:00", "Z"), *pair)
        for period in periods
        for pair in EXPECTED_CANDIDATES[period.name]
    ]
    assert [
        (row["split"], row["cutoff"], row["u"], row["v"])
        for row in dataset.rows
    ] == expected_rows
    assert [
        row["y"]
        for row in dataset.rows
    ] == [
        label
        for period in periods
        for label in expected_labels[period.name]
    ]
    assert dataset.feature_columns == FEATURE_COLUMNS
    assert tuple(dataset.rows[0][column] for column in FEATURE_COLUMNS) == pytest.approx(
        (0, 0, 1, 2**-0.5, 0, 1 / 3)
    )
    for period in periods:
        labels = [
            row["y"] for row in dataset.rows if row["split"] == period.name
        ]
        assert set(labels) == {0, 1}
        assert dataset.quality["periods"][period.name]["observed_until"] == (
            OBSERVED_UNTIL.isoformat().replace("+00:00", "Z")
        )
        assert tuple(
            (row["u"], row["v"])
            for row in dataset.rows
            if row["split"] == period.name
        ) == EXPECTED_CANDIDATES[period.name]
    assert ("train_a", "dev:a", "dev:b") in {
        (row["split"], row["u"], row["v"]) for row in dataset.rows
    }
    assert all(
        ("dev:a", "dev:b") not in EXPECTED_CANDIDATES[period.name]
        for period in periods[1:]
    )
    assert {row["y"] for row in dataset.rows if row["split"] in {"train_a", "train_b"}} == {
        0,
        1,
    }

    config = _temporary_project(tmp_path, {"ml": ml_config, "splits": split_spec})
    trained = train_and_evaluate(dataset, config)
    loaded = load_model_bundle(trained.artifact_paths["evaluation_model"])

    expected_artifact_names = {
        "evaluation_model",
        "model_card",
        "evaluation",
        "feature_columns",
    }
    assert set(trained.artifact_paths) == expected_artifact_names
    assert all(path.is_file() for path in trained.artifact_paths.values())
    assert all(
        path.is_relative_to(tmp_path.resolve())
        for path in trained.artifact_paths.values()
    )
    assert {path.name for path in trained.artifact_paths.values()} == {
        "evaluation_model.joblib",
        "model_card.json",
        "evaluation.json",
        "feature_columns.json",
    }
    assert trained.model_card["parameters"] == ml_config["parameters"]
    assert trained.model_card["final_refit_periods"] == [
        "train_a",
        "train_b",
        "validation",
    ]
    assert trained.model_card["final_fit_class_counts"] == {
        "negative": 9,
        "positive": 3,
        "total": 12,
    }
    assert trained.evaluation["validation"]["class_counts"] == {
        "negative": 2,
        "positive": 1,
    }
    assert trained.evaluation["test"]["class_counts"] == {
        "negative": 1,
        "positive": 1,
    }
    assert loaded.model_id == trained.model_id
    assert loaded.model_card == trained.model_card
    assert trained.model_card["identity_provenance"] == SYNTHETIC_IDENTITY_PROVENANCE
    assert loaded.model_card["identity_provenance"] == SYNTHETIC_IDENTITY_PROVENANCE
    assert loaded.evaluation == trained.evaluation
    assert loaded.feature_columns == trained.feature_columns == FEATURE_COLUMNS
    assert loaded.feature_schema_version == trained.feature_schema_version == SCHEMA_VERSION

    inference_asof = _asof_bundle(comments, contributions, INFERENCE_CUTOFF)
    historical_snapshot = build_snapshot(
        inference_asof,
        None,
        INFERENCE_CUTOFF,
        "historical",
    )
    technical_active_snapshot = build_snapshot(
        inference_asof,
        INFERENCE_R12_START,
        INFERENCE_CUTOFF,
        "technical_active",
    )
    ml_snapshot = build_snapshot(
        inference_asof,
        INFERENCE_F6_START,
        INFERENCE_CUTOFF,
        "ml",
    )
    history_social_pairs = frozenset(
        tuple(sorted((edge["src"], edge["dst"])))
        for edge in historical_snapshot.social_edges
    )
    context = AnalysisContext(
        metadata=Metadata(
            run_id="synthetic-inference-context",
            source_manifest_hash="synthetic-fixed-identity-map",
            config_hash="synthetic-prepared-splits",
            analysis_cutoff=INFERENCE_CUTOFF,
            purpose="analysis",
            status="ok",
        ),
        historical_snapshot=historical_snapshot,
        technical_active_snapshot=technical_active_snapshot,
        ml_snapshot=ml_snapshot,
        history_social_pairs=history_social_pairs,
        quality={
            "synthetic_history_only": True,
            "identity_provenance": loaded.model_card["identity_provenance"],
        },
        model_info={"model_id": loaded.model_id},
    )
    new_pair = ("dev:c", "dev:d")
    new_pair_features = compute_pair_features(ml_snapshot, new_pair)
    probe = [[new_pair_features[column] for column in FEATURE_COLUMNS]]
    trained_prediction = trained.model.predict_proba(probe)
    loaded_prediction = loaded.model.predict_proba(probe)
    trained_positive_index = list(trained.model.classes_).index(1)
    loaded_positive_index = list(loaded.model.classes_).index(1)
    trained_expected_score = trained_prediction[0, trained_positive_index]
    loaded_expected_score = loaded_prediction[0, loaded_positive_index]
    inference_results = score_pairs(
        context,
        [("dev:a", "dev:b"), new_pair],
        loaded,
    )

    assert ("dev:a", "dev:b") in history_social_pairs
    assert ("dev:c", "dev:d") not in history_social_pairs
    assert inference_results[0].score is None
    assert inference_results[0].eligible is False
    assert "historical" in inference_results[0].reason
    assert inference_results[1].eligible is True
    assert inference_results[1].score_type == "rf_uncalibrated"
    assert trained_prediction == pytest.approx(loaded_prediction)
    assert inference_results[1].score == pytest.approx(trained_expected_score)
    assert inference_results[1].score == pytest.approx(loaded_expected_score)

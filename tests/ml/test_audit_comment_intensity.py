import json
import runpy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from contracts.types import FEATURE_COLUMNS, GraphSnapshot, Metadata
from devrescue.data.event_provider import MlEventInputs
from devrescue.ml.coverage import APPROVED_PROXY
from scripts import audit_comment_intensity as ci

ARGS = ["--sha-reference-dir", "fixture", "--assume-last-pr-coverage"]


def event(src, dst, when, key):
    return dict(commenter_id=src, author_id=dst, created_at=when, event_id=key, pr_id=1)


def fixture_data(period, n):
    start = period.feature_start
    comments = tuple(event("a", "c", start, f"a{i}") for i in range(n)) + (
        event("b", "c", start, "b1"),
        event("b", "c", period.cutoff - timedelta(microseconds=1), "b2"),
    )
    meta = Metadata(
        run_id="fixture",
        config_hash="config",
        source_manifest_hash="source",
        purpose="ml",
        status="partial",
        window_start=start,
        window_end=period.cutoff,
        analysis_cutoff=period.cutoff,
    )
    snapshot = GraphSnapshot(
        metadata=meta,
        social_nodes=("a", "b", "c", "iso"),
        social_edges=(dict(src="a", dst="c", weight=n), dict(src="b", dst="c", weight=2)),
        technical_developers=("iso",),
        modules=("module:m",),
        technical_edges=(dict(developer_id="iso", module_id="module:m", weight=1),),
    )
    return snapshot, comments


def test_repeated_owner_and_both_roles_with_boundaries():
    p = ci.PERIODS[0]
    snapshot, comments = fixture_data(p, 3)
    snapshot = replace(
        snapshot, social_edges=snapshot.social_edges + (dict(src="c", dst="a", weight=1),)
    )
    comments += (
        event("c", "a", p.feature_start, "reply"),
        event("a", "c", p.feature_start - timedelta(microseconds=1), "old"),
        event("b", "c", p.cutoff, "cutoff"),
        event("a", "c", p.cutoff + timedelta(days=1), "future"),
    )
    counts = ci.participation(comments, snapshot, p)
    assert dict(counts) == {"a": 4, "b": 2, "c": 6, "iso": 0}
    assert ci.pair_intensity(counts, "a", "b") == ci.pair_intensity(counts, "b", "a") == 2
    assert ci.pair_intensity(counts, "iso", "a") == 0


@pytest.mark.parametrize(
    "edge", [dict(src="a", dst="c", weight=2), dict(src="c", dst="a", weight=1)]
)
def test_mismatched_weight_or_reversed_edge_is_rejected(edge):
    p = ci.PERIODS[0]
    snapshot, comments = fixture_data(p, 1)
    changed = replace(snapshot, social_edges=(edge, snapshot.social_edges[1]))
    with pytest.raises(ValueError, match="train_a.*disagree"):
        ci.participation(comments, changed, p)


def test_group_separation_ignores_roundoff():
    def obs(count, value, label, epsilon=0):
        row = dict.fromkeys(FEATURE_COLUMNS, 0.0)
        row.update(common_neighbors=count, jaccard=0.5 + epsilon, y=label)
        return row, value

    summary = ci.summarize(
        [
            obs(1, 1, 1),
            obs(1, 1, 0, 5e-13),
            obs(2, 2, 1),
            obs(2, 1, 0),
            obs(2, 2, 0),
            obs(3, 4, 1),
            obs(3, 0, 0),
        ]
    )
    assert summary["six_feature_groups"] == dict(
        mixed=3,
        fully_separated=1,
        partially_separated=1,
        unchanged=1,
        opposite_pairs_before=4,
        opposite_pairs_remaining=2,
    )


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = Path("config")
    config.mkdir()
    default = Path(ci.__file__).resolve().parents[1] / "config/default.json"
    (config / "default.json").write_bytes(default.read_bytes())
    (config / "ml.json").write_text(json.dumps({"assumed_coverage": APPROVED_PROXY}))
    ml = Path("artifacts/ml")
    ml.mkdir(parents=True)
    for name in (
        "evaluation_model.joblib",
        "model_card.json",
        "evaluation.json",
        "feature_columns.json",
        "fixture.zip",
    ):
        (ml / name).write_bytes(b"synthetic")
    identity = dict(identity_policy=ci.POLICY, observed_until=None)
    clean = SimpleNamespace(
        metadata=fixture_data(ci.PERIODS[0], 1)[0].metadata,
        quality={"identity_provenance": identity},
    )
    loader = Mock(return_value=clean)
    monkeypatch.setattr(ci, "load_events", loader)
    return loader


def test_only_a_b_with_independent_windows_and_unchanged_delivery(sandbox, monkeypatch):
    calls = []
    histories = {}

    def prepare(clean, p):
        calls.append(p.name)
        snapshot, comments = fixture_data(p, {"train_a": 1, "train_b": 3}[p.name])
        previous = tuple(r for history in histories.values() for r in history.comments)
        histories[p.cutoff] = SimpleNamespace(
            metadata=snapshot.metadata, comments=previous + comments, quality=clean.quality
        )
        ctx = SimpleNamespace(
            metadata=snapshot.metadata,
            ml_snapshot=snapshot,
            quality={"technical": {}},
            history_social_pairs=frozenset({("a", "c"), ("b", "c")}),
        )
        target = event("b", "a", p.cutoff, "target")
        return MlEventInputs(ctx, (target,), None, "INCOMPLETE_HORIZON")

    history = Mock(side_effect=lambda clean, cutoff: histories[cutoff])
    monkeypatch.setattr(ci, "get_events_asof", history)
    monkeypatch.setattr(ci, "prepare_ml_event_inputs", prepare)
    monkeypatch.setattr("scripts.audit_adamic_adar.audit", Mock(side_effect=AssertionError))
    before = ci.protected_hashes()
    ci.main(ARGS)
    assert calls == ["train_a", "train_b"]
    assert [c.args[1] for c in history.call_args_list] == [p.cutoff for p in ci.PERIODS]
    report = json.loads((ci.OUTPUT / "summary.json").read_text())
    assert report["feature_columns"] == list(FEATURE_COLUMNS)
    assert list(report["periods"]) == calls
    for name, total, intensity in [("train_a", 3, 1), ("train_b", 5, 2)]:
        period = report["periods"][name]
        assert period["comment_count"] == total
        assert period["directed_weights_match"] is True
        assert period["positive"]["mean"] == intensity
        assert period["negative"]["count"] == period["negative"]["zeros"] == 3
    assert report["pooled"]["positive"]["count"] == 2
    hashes = json.loads((ci.OUTPUT / "sha256.json").read_text())
    assert hashes["match"] and hashes["before"] == hashes["after"] == before
    assert len(before) == 5


def test_import_inert_and_no_overwrite(sandbox, monkeypatch):
    monkeypatch.setattr("devrescue.data.raw_io.load_events", Mock(side_effect=AssertionError))
    runpy.run_path(ci.__file__, run_name="isolated_import")
    assert not ci.OUTPUT.exists()
    ci.OUTPUT.mkdir()
    previous = ci.OUTPUT / "summary.json"
    previous.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        ci.main(ARGS)
    assert previous.read_bytes() == b"keep"
    sandbox.assert_not_called()


def test_changed_hash_blocks_summary(sandbox, monkeypatch):
    monkeypatch.setattr(ci, "protected_hashes", Mock(side_effect=[{"a": "1"}, {"a": "2"}]))
    monkeypatch.setattr(ci, "audit", Mock(return_value={}))
    with pytest.raises(RuntimeError, match="hashes changed"):
        ci.main(ARGS)
    assert not (ci.OUTPUT / "summary.json").exists()
    assert not json.loads((ci.OUTPUT / "sha256.json").read_text())["match"]

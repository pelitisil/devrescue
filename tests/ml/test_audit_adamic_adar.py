import json
import math
import runpy
from copy import deepcopy
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import networkx as nx
import pytest

from contracts.types import FEATURE_COLUMNS, GraphSnapshot, Metadata
from devrescue.data.event_provider import MlEventInputs
from devrescue.ml.coverage import APPROVED_PROXY
from scripts import audit_adamic_adar as aa

ARGS = ["--sha-reference-dir", "synthetic", "--assume-last-pr-coverage"]


def snapshot(period):
    edges = [("a", "w", 8), ("w", "a", 4), ("w", "b", 3)]
    if period.name == "train_b":
        edges.append(("c", "w", 17))
    return GraphSnapshot(
        metadata=Metadata(
            run_id="fixture",
            source_manifest_hash="fixture",
            config_hash="fixture",
            analysis_cutoff=period.cutoff,
            window_start=period.feature_start,
            window_end=period.cutoff,
            purpose="ml",
            status="partial",
        ),
        social_nodes=("a", "b", "c", "w"),
        social_edges=tuple(dict(src=u, dst=v, weight=n) for u, v, n in edges),
        technical_developers=("iso",),
        modules=("module:m",),
        technical_edges=({"developer_id": "iso", "module_id": "module:m", "weight": 7},),
    )


def test_unique_unweighted_degree_symmetry_and_technical_isolate():
    original = snapshot(aa.PERIODS[0])
    before = deepcopy(original)
    graph = aa.social_graph(original)
    assert graph["w"] == {"a", "b"}
    assert graph["iso"] == set()
    assert aa.adamic_adar(graph, "a", "b") == pytest.approx(1 / math.log(2))
    assert aa.adamic_adar(graph, "a", "b") == aa.adamic_adar(graph, "b", "a")
    assert aa.adamic_adar(graph, "iso", "a") == 0.0
    assert aa.adamic_adar(graph, "c", "b") == 0.0
    assert original == before


def test_reject_self_loops_and_self_pairs():
    snap = snapshot(aa.PERIODS[0])
    with pytest.raises(ValueError, match="self-loop"):
        aa.social_graph(replace(snap, social_edges=({"src": "a", "dst": "a", "weight": 1},)))
    with pytest.raises(ValueError, match="distinct"):
        aa.adamic_adar(aa.social_graph(snap), "a", "a")


def test_against_networkx_including_multiple_common_neighbors():
    snap = snapshot(aa.PERIODS[1])
    more = (dict(src="a", dst="c", weight=2), dict(src="b", dst="c", weight=7))
    graph = aa.social_graph(replace(snap, social_edges=snap.social_edges + more))
    reference = nx.Graph([("a", "w"), ("b", "w"), ("c", "w"), ("c", "a"), ("b", "c")])
    reference.add_node("iso")
    for u, v, expected in nx.adamic_adar_index(reference, list(combinations(reference, 2))):
        value = aa.adamic_adar(graph, u, v)
        assert math.isfinite(value) and value >= 0.0
        assert value == pytest.approx(expected, abs=1e-12, rel=1e-12)


def test_mixed_groups_and_roundoff():
    def obs(y, count, score, cosine=0.5):
        row = dict.fromkeys(FEATURE_COLUMNS, 0.0)
        row.update(y=y, common_neighbors=count, technical_cosine=cosine)
        return row, score

    rows = [
        obs(1, 1, 1.0),
        obs(0, 1, 1.0 + 5e-13, 0.5 + 5e-13),
        obs(1, 2, 1.0),
        obs(0, 2, 1.0),
        obs(0, 2, 1.5),
        obs(1, 3, 1.5),
        obs(0, 3, 2.0),
        obs(0, 4, 2.0),
    ]
    before = deepcopy(rows)
    expected = dict(
        mixed=3,
        unchanged=1,
        partially_separated=1,
        fully_separated=1,
        opposite_pairs_before=4,
        opposite_pairs_remaining=2,
    )
    assert aa.mixed_groups(rows) == aa.mixed_groups(rows[::-1]) == expected
    assert rows == before
    assert aa.describe([]) == {"count": 0}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = Path("config")
    config.mkdir()
    default = Path(aa.__file__).resolve().parents[1] / "config/default.json"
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
        (ml / name).write_bytes(b"opaque synthetic fixture")
    clean = SimpleNamespace(
        metadata=snapshot(aa.PERIODS[0]).metadata,
        quality={
            "identity_provenance": {
                "identity_policy": "retrospective_sha_standardization",
                "observed_until": None,
            }
        },
    )
    loader = Mock(return_value=clean)
    monkeypatch.setattr(aa, "load_events", loader)
    return loader


def test_only_two_periods_and_each_uses_its_own_graph(workspace, monkeypatch):
    calls = []

    def provider(clean, period):
        assert period.name in ("train_a", "train_b")
        calls.append(period.name)
        snap = snapshot(period)
        context = SimpleNamespace(
            metadata=snap.metadata,
            ml_snapshot=snap,
            quality={"technical": {}},
            history_social_pairs=frozenset((e["src"], e["dst"]) for e in snap.social_edges),
        )
        target = dict(commenter_id="b", author_id="a", created_at=period.cutoff)
        return MlEventInputs(context, (target,), None, "INCOMPLETE_HORIZON")

    monkeypatch.setattr(aa, "prepare_ml_event_inputs", provider)
    monkeypatch.setattr(
        "devrescue.ml.dataset.build_temporal_dataset", Mock(side_effect=AssertionError)
    )
    before = aa.protected_hashes()
    aa.main(ARGS)
    assert calls == ["train_a", "train_b"]
    assert workspace.call_args.args[0].values["identity_policy"] == aa.POLICY
    hashes = json.loads((aa.OUTPUT / "sha256.json").read_text())
    assert hashes["match"] and hashes["before"] == hashes["after"] == before
    assert len(before) == 5
    report = json.loads((aa.OUTPUT / "summary.json").read_text())
    assert report["feature_columns"] == list(FEATURE_COLUMNS)
    assert list(report["periods"]) == calls
    for name, degree in zip(calls, (2, 3), strict=True):
        period = report["periods"][name]
        assert period["positive"]["count"] == 1
        assert period["positive"]["mean"] == pytest.approx(1 / math.log(degree))
        assert period["negative"]["count"] == 10 - degree - 1
    assert report["pooled"]["positive"]["count"] == 2
    assert report["pooled"]["negative"]["count"] == 13


def test_import_is_inert_and_never_overwrite(workspace, monkeypatch):
    monkeypatch.setattr("devrescue.data.raw_io.load_events", Mock(side_effect=AssertionError))
    runpy.run_path(aa.__file__, run_name="isolated_import")
    assert not aa.OUTPUT.exists()
    aa.OUTPUT.mkdir()
    previous = aa.OUTPUT / "summary.json"
    previous.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        aa.main(ARGS)
    workspace.assert_not_called()
    assert previous.read_bytes() == b"keep"


def test_hash_mismatch_blocks_summary(workspace, monkeypatch):
    hashes = Mock(side_effect=[{"fixture": "before"}, {"fixture": "after"}])
    monkeypatch.setattr(aa, "protected_hashes", hashes)
    monkeypatch.setattr(aa, "audit", Mock(return_value={}))
    with pytest.raises(RuntimeError, match="hashes changed"):
        aa.main(ARGS)
    assert not (aa.OUTPUT / "summary.json").exists()
    assert not json.loads((aa.OUTPUT / "sha256.json").read_text())["match"]

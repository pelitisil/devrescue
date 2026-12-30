"""KAB02: küçük ağlarda elle hesaplanan merkezilik ve topluluklar."""

from dataclasses import replace
from datetime import UTC, datetime

import networkx as nx
import pytest

from contracts.types import GraphSnapshot, Metadata
from devrescue.analysis.metrics import compute_metrics
from devrescue.graphs.builders import build_undirected_social_edges


def historical(nodes=(), edges=()):
    return GraphSnapshot(
        metadata=Metadata(
            run_id="kab02", source_manifest_hash="", config_hash="",
            analysis_cutoff=datetime(2015, 8, 6, tzinfo=UTC), purpose="historical", status="ok",
        ),
        social_nodes=nodes,
        social_edges=tuple({"src": u, "dst": v, "weight": w} for u, v, w in edges),
        technical_developers=(), modules=(), technical_edges=(),
    )


def test_directed_chain_matches_hand_calculations():
    a, b, c = "dev:a", "dev:b", "dev:c"
    result = compute_metrics(historical((a, b, c), ((a, b, 2), (b, c, 7))))
    rows = {row["developer_id"]: row for row in result.developer_metrics}
    assert result.graph_type == "directed"
    assert result.graph_summary == {
        "node_count": 3, "edge_count": 2, "density": 1 / 3,
        "weak_component_count": 1, "largest_component_size": 3,
        "undirected_density": 2 / 3, "connected_component_count": 1, "community_count": 1,
    }
    expected = {
        "in_degree_centrality": (0, 1 / 2, 1 / 2),
        "out_degree_centrality": (1 / 2, 1 / 2, 0),
        "betweenness_centrality": (0, 1 / 2, 0),
        "closeness_centrality": (0, 1 / 2, 2 / 3),
        "pagerank": (400 / 2169, 740 / 2169, 1029 / 2169),
    }
    for key, values in expected.items():
        assert [rows[node][key] for node in (a, b, c)] == pytest.approx(values, abs=2e-6)


def test_pagerank_uses_comment_weights_and_records_reproducibility_parameters():
    a, b, c = "dev:a", "dev:b", "dev:c"
    result = compute_metrics(historical((a, b, c), ((a, b, 3), (a, c, 1))))
    assert [row["pagerank"] for row in result.developer_metrics] == pytest.approx(
        (20 / 77, 131 / 308, 97 / 308), abs=2e-6,
    )
    assert result.parameters == {
        "networkx_version": nx.__version__, "degree_weight": None,
        "betweenness_normalized": True, "betweenness_weight": None,
        "closeness_wf_improved": True, "closeness_distance": None,
        "pagerank_alpha": 0.85, "pagerank_weight": "weight", "louvain_weight": "weight",
        "louvain_resolution": 1, "louvain_seed": 42,
    }


def test_louvain_sums_reciprocal_edges_is_deterministic_and_ignores_technical_links():
    a, b, c, d, e = [f"dev:{name}" for name in "abcde"]
    snapshot = historical((e, c, a, b, d), ((a, b, 2), (b, a, 3), (c, d, 7)))
    snapshot = replace(
        snapshot, technical_developers=(a, c), modules=("module:m",),
        technical_edges=tuple(
            {"developer_id": dev, "module_id": "module:m", "weight": 1} for dev in (a, c)
        ),
    )
    assert build_undirected_social_edges(snapshot) == (
        {"src": a, "dst": b, "weight": 5}, {"src": c, "dst": d, "weight": 7},
    )
    expected = {a: 1, b: 1, c: 2, d: 2, e: 3}
    shuffled = replace(snapshot, social_nodes=snapshot.social_nodes[::-1],
                       social_edges=snapshot.social_edges[::-1])
    assert compute_metrics(snapshot).community_id == expected
    assert compute_metrics(shuffled).community_id == expected


@pytest.mark.parametrize("count", [0, 1, 3])
def test_empty_and_edgeless_networks(count):
    nodes = tuple(f"dev:{index}" for index in range(count))
    result = compute_metrics(historical(nodes))
    assert result.graph_summary == {
        "node_count": count, "edge_count": 0, "density": 0,
        "weak_component_count": count, "largest_component_size": min(count, 1),
        "undirected_density": 0, "connected_component_count": count, "community_count": count,
    }
    assert result.community_id == dict(zip(nodes, range(1, count + 1), strict=True))
    for row in result.developer_metrics:
        assert row["pagerank"] == pytest.approx(1 / count)
        assert row["betweenness_centrality"] == row["closeness_centrality"] == 0


def test_invalid_purpose_and_missing_social_endpoint_are_rejected():
    snapshot = historical(("dev:a",), (("dev:a", "dev:b", 2),))
    with pytest.raises(ValueError, match="social_nodes"):
        compute_metrics(snapshot)
    with pytest.raises(ValueError, match="historical"):
        compute_metrics(replace(snapshot, metadata=replace(snapshot.metadata, purpose="ml")))

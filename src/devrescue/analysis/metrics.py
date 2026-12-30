"""Sosyal ağ metrikleri — Kişi 4, Elif Nur Aydın."""

import networkx as nx

from contracts.types import GraphSnapshot, MetricsBundle, Row
from devrescue.graphs.builders import build_undirected_social_edges


def _build_social_graph(snapshot: GraphSnapshot) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(snapshot.social_nodes))

    for edge in snapshot.social_edges:
        source, target = edge["src"], edge["dst"]
        if source not in graph or target not in graph:
            raise ValueError("Social edge endpoints must belong to social_nodes.")
        graph.add_edge(source, target, weight=edge["weight"])

    return graph


def _summarize_directed_graph(graph: nx.DiGraph) -> Row:
    components = list(nx.weakly_connected_components(graph))
    return {
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "density": nx.density(graph),
        "weak_component_count": len(components),
        "largest_component_size": max((len(group) for group in components), default=0),
    }


def compute_metrics(snapshot: GraphSnapshot) -> MetricsBundle:
    if snapshot.metadata.purpose != "historical":
        raise ValueError("Social metrics require a historical snapshot.")

    parameters = {
        "networkx_version": nx.__version__,
        "degree_weight": None,
        "betweenness_normalized": True,
        "betweenness_weight": None,
        "closeness_wf_improved": True,
        "closeness_distance": None,
        "pagerank_alpha": 0.85,
        "pagerank_weight": "weight",
        "louvain_weight": "weight",
        "louvain_resolution": 1,
        "louvain_seed": 42,
    }
    graph = _build_social_graph(snapshot)

    undirected = nx.Graph()
    undirected.add_nodes_from(graph.nodes)
    for edge in build_undirected_social_edges(snapshot):
        undirected.add_edge(edge["src"], edge["dst"], weight=edge["weight"])

    if undirected.number_of_edges() == 0:
        communities = [{node} for node in undirected]
    else:
        communities = nx.community.louvain_communities(
            undirected,
            weight=parameters["louvain_weight"],
            resolution=parameters["louvain_resolution"],
            seed=parameters["louvain_seed"],
        )

    community_id = {}
    for number, members in enumerate(sorted(communities, key=min), start=1):
        for node in sorted(members):
            community_id[node] = number

    max_degree = max(graph.number_of_nodes() - 1, 1)
    betweenness = nx.betweenness_centrality(
        graph, normalized=parameters["betweenness_normalized"],
        weight=parameters["betweenness_weight"],
    )
    closeness = nx.closeness_centrality(
        graph, distance=parameters["closeness_distance"],
        wf_improved=parameters["closeness_wf_improved"],
    )
    pagerank = nx.pagerank(
        graph, alpha=parameters["pagerank_alpha"], weight=parameters["pagerank_weight"],
    )

    developer_metrics = tuple(
        {
            "developer_id": node,
            "in_degree_centrality": graph.in_degree(node) / max_degree,
            "out_degree_centrality": graph.out_degree(node) / max_degree,
            "betweenness_centrality": betweenness[node],
            "closeness_centrality": closeness[node],
            "pagerank": pagerank[node],
        }
        for node in graph
    )

    return MetricsBundle(
        metadata=snapshot.metadata,
        developer_metrics=developer_metrics,
        graph_summary={
            **_summarize_directed_graph(graph),
            "undirected_density": nx.density(undirected),
            "connected_component_count": nx.number_connected_components(undirected),
            "community_count": len(communities),
        },
        community_id=community_id,
        parameters=parameters,
        graph_type="directed",
    )

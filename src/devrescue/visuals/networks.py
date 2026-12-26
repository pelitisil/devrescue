"""DevRescue ağ görselleri — Kişi 4, Elif Nur Aydın."""

from pathlib import Path

import networkx as nx
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from contracts.types import GraphSnapshot, MetricsBundle, VisualBundle
from devrescue.graphs.builders import build_undirected_social_edges

BLUE = "#2563eb"
AMBER = "#b45309"
PALETTE = (
    "#2563eb", "#047857", "#7c3aed", "#be185d", "#b45309",
    "#0e7490", "#a21caf", "#4338ca", "#3f6212", "#b91c1c",
    "#1e40af", "#6d28d9", "#0f766e", "#9a3412", "#9f1239",
)

SOCIAL_CAPTION = (
    "Sosyal ağ. Oklar yorum yapan geliştiriciden PR sahibine gider. "
    "Renkler Louvain topluluğunu, düğüm boyutu PageRank'i gösterir."
)
TECHNICAL_CAPTION = (
    "Teknik katkı ağı. Mavi daireler geliştiricileri, turuncu kareler modülleri gösterir. "
    "Çizgi kalınlığı commit–modül katkısı sayısına göre artar."
)


def _social_positions(snapshot: GraphSnapshot) -> dict:
    graph = nx.Graph()
    graph.add_nodes_from(sorted(snapshot.social_nodes))
    graph.add_edges_from(
        (edge["src"], edge["dst"]) for edge in build_undirected_social_edges(snapshot)
    )
    if not graph.number_of_nodes():
        return {}
    if not graph.number_of_edges():
        return nx.circular_layout(graph, scale=500)
    positions = nx.forceatlas2_layout(
        graph, seed=42, max_iter=200, scaling_ratio=8, gravity=0.8,
        strong_gravity=True, node_size={node: 4 for node in graph},
    )
    return nx.rescale_layout_dict(positions, scale=500)


def _social_image(snapshot: GraphSnapshot, metrics: MetricsBundle, path: Path) -> None:
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(snapshot.social_nodes))
    for edge in snapshot.social_edges:
        graph.add_edge(edge["src"], edge["dst"], weight=edge["weight"])

    figure = Figure(figsize=(11, 7), layout="constrained", facecolor="white")
    ax = figure.subplots()
    ax.set_title("RxJava · Sosyal etkileşim ağı", loc="left", fontweight="bold")
    ax.set_axis_off()
    if not graph.number_of_nodes():
        ax.text(0.5, 0.5, "Sosyal ağ boş", ha="center", va="center", transform=ax.transAxes)
    else:
        ranks = {row["developer_id"]: row["pagerank"] for row in metrics.developer_metrics}
        max_rank = max(ranks.values(), default=0) or 1
        groups = metrics.community_id
        positions = _social_positions(snapshot)
        sizes = [30 + 360 * ranks[node] / max_rank for node in graph]
        nx.draw_networkx_edges(
            graph, positions, node_size=sizes, arrows=True, arrowsize=10,
            width=[min(3, 0.55 + data["weight"] ** 0.5 / 3)
                   for _, _, data in graph.edges(data=True)],
            edge_color="#64748b", alpha=0.55, connectionstyle="arc3,rad=0.12", ax=ax,
        )
        nx.draw_networkx_nodes(
            graph, positions, node_size=sizes,
            node_color=[PALETTE[(groups[node] - 1) % len(PALETTE)] for node in graph],
            linewidths=0, ax=ax,
        )
        labels = list(graph) if len(graph) <= 18 else sorted(
            graph, key=lambda node: (-ranks[node], node)
        )[:5]
        nx.draw_networkx_labels(
            graph, positions, labels={node: node.removeprefix("dev:") for node in labels},
            font_size=8, font_color="#14233b", ax=ax,
        )
        ax.legend(
            handles=[
                Line2D([], [], marker="o", linestyle="none", label=f"Topluluk {group}",
                       color=PALETTE[(group - 1) % len(PALETTE)])
                for group in sorted(set(groups.values()))
            ],
            loc="upper right", frameon=True, fontsize=8, ncols=2,
        )
    figure.savefig(path, dpi=165)


def _technical_image(snapshot: GraphSnapshot, path: Path) -> None:
    graph = nx.Graph()
    developers = [("developer", node) for node in sorted(snapshot.technical_developers)]
    modules = [("module", node) for node in sorted(snapshot.modules)]
    graph.add_nodes_from(developers)
    graph.add_nodes_from(modules)
    for edge in snapshot.technical_edges:
        graph.add_edge(
            ("developer", edge["developer_id"]), ("module", edge["module_id"]),
            weight=edge["weight"],
        )

    figure = Figure(figsize=(11, 7), layout="constrained", facecolor="white")
    ax = figure.subplots()
    ax.set_title("RxJava · Teknik katkı ağı", loc="left", fontweight="bold")
    ax.set_axis_off()
    if not graph.number_of_nodes():
        ax.text(0.5, 0.5, "Teknik ağ boş", ha="center", va="center", transform=ax.transAxes)
    else:
        positions = {}
        for center, nodes in ((-1.1, developers), (1.1, modules)):
            ordered = sorted(nodes, key=lambda node: (-graph.degree(node, weight="weight"), node))
            columns = min(6, max(1, round((len(ordered) / 1.8) ** 0.5)))
            rows = (len(ordered) + columns - 1) // columns
            for index, node in enumerate(ordered):
                row, column = divmod(index, columns)
                positions[node] = (
                    center + 0.27 * (column - (columns - 1) / 2),
                    0.21 * ((rows - 1) / 2 - row),
                )

        nx.draw_networkx_edges(
            graph, positions,
            width=[min(3.5, 0.6 + data["weight"] ** 0.5 / 3)
                   for _, _, data in graph.edges(data=True)],
            edge_color="#64748b", alpha=0.3 if graph.number_of_edges() > 50 else 0.65, ax=ax,
        )
        nx.draw_networkx_nodes(
            graph, positions, nodelist=developers, node_color=BLUE, node_size=65, ax=ax,
        )
        nx.draw_networkx_nodes(
            graph, positions, nodelist=modules, node_color=AMBER, node_shape="s", node_size=65, ax=ax,
        )
        if len(graph) <= 18:
            label_positions = {node: (x, y - 0.035) for node, (x, y) in positions.items()}
            nx.draw_networkx_labels(
                graph, label_positions, labels={
                    node: node[1].removeprefix("dev:").removeprefix("module:")
                    for node in graph
                }, font_size=8, font_color="#14233b", ax=ax,
            )
        ax.legend(
            handles=[
                Line2D([], [], marker="o", linestyle="none", label="Geliştirici", color=BLUE),
                Line2D([], [], marker="s", linestyle="none", label="Modül", color=AMBER),
            ],
            loc="upper right", frameon=True, fontsize=8,
        )
    figure.savefig(path, dpi=165)


def _representative_image(path: Path) -> None:
    figure = Figure(figsize=(9, 4.7), layout="constrained", facecolor="white")
    ax = figure.subplots()
    ax.set_title("Temsilî ağ şeması", loc="left", fontweight="bold")
    ax.set_xlim(-0.3, 3.8)
    ax.set_ylim(-0.2, 2.6)
    ax.set_axis_off()

    for name, x, y, marker, color in (
        ("Geliştirici A", 0.35, 1.78, "o", BLUE),
        ("Geliştirici B", 0.35, 0.57, "o", BLUE),
        ("Modül X", 3.1, 1.78, "s", AMBER),
        ("Modül Y", 3.1, 0.57, "s", AMBER),
    ):
        ax.scatter(x, y, s=150, marker=marker, color=color, zorder=3)
        ax.text(x, y - 0.23, name, ha="center", va="top")

    ax.annotate(
        "", xy=(0.35, 0.57), xytext=(0.35, 1.78),
        arrowprops={"arrowstyle": "->", "color": "#334155", "linewidth": 1.7,
                    "shrinkA": 7, "shrinkB": 8, "connectionstyle": "arc3,rad=-0.28"},
    )
    ax.text(0.46, 1.1, "2 PR yorumu", va="center")
    for y, label, line_width in ((1.78, "3 katkı", 2.4), (0.57, "1 katkı", 1.0)):
        ax.plot([0.35, 3.1], [y, y], color="#64748b", linewidth=line_width, zorder=1)
        ax.text(1.72, y + 0.11, label, ha="center")
    figure.savefig(path, dpi=165)


def render_networks(
    snapshot: GraphSnapshot, metrics: MetricsBundle, output_dir: Path
) -> VisualBundle:
    """Streamlit ve rapor için üç hazır PNG üret."""
    output_dir.mkdir(parents=True, exist_ok=True)
    social = output_dir / "social_network.png"
    technical = output_dir / "technical_network.png"
    representative = output_dir / "network_schema.png"

    _social_image(snapshot, metrics, social)
    _technical_image(snapshot, technical)
    _representative_image(representative)
    return VisualBundle(
        metadata=snapshot.metadata,
        files=(social, technical, representative),
        captions=(
            SOCIAL_CAPTION,
            TECHNICAL_CAPTION,
            "Temsilî şema. Ok PR yorumunun yönünü, çizgi geliştirici–modül katkısını gösterir.",
        ),
    )

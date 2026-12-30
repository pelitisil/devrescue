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
        community_ids = sorted(set(groups.values()))
        legend = [
            Line2D([], [], marker="o", linestyle="none", label=f"Topluluk {group}",
                   color=PALETTE[(group - 1) % len(PALETTE)])
            for group in community_ids[:len(PALETTE)]
        ]
        omitted = len(community_ids) - len(legend)
        if omitted:
            legend.append(Line2D([], [], linestyle="none", label=f"+{omitted} topluluk"))
        ax.legend(handles=legend, loc="upper right", frameon=True, fontsize=8, ncols=2)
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
        labels = []
        for center, nodes in ((-1.1, developers), (1.1, modules)):
            ordered = sorted(nodes, key=lambda node: (-graph.degree(node, weight="weight"), node))
            if len(graph) > 18:
                labels.extend(sorted(nodes, key=lambda node: (-graph.degree(node), node))[:3])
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
            labels = list(graph)
        nx.draw_networkx_labels(
            graph,
            {node: (x, y - 0.048) for node, (x, y) in positions.items()},
            labels={node: node[1].removeprefix("dev:").removeprefix("module:") for node in labels},
            font_size=8, font_color="#14233b",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.82, "pad": 0.5}, ax=ax,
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
    ax.set_xlim(-0.3, 5.8)
    ax.set_ylim(-0.35, 2.65)
    ax.set_axis_off()

    a, b, c, d = (0.45, 2.05), (2.05, 2.05), (0.45, 0.9), (2.05, 0.9)
    x, y = (4.85, 2.05), (4.85, 0.9)
    social_color, technical_color, proposed_color = "#334155", "#64748b", "#047857"
    ax.annotate(
        "", xy=c, xytext=a,
        arrowprops={"arrowstyle": "-|>", "color": social_color, "linewidth": 1.7,
                    "shrinkA": 9, "shrinkB": 9, "connectionstyle": "arc3,rad=-0.26"},
    )
    ax.text(0.8, 1.49, "2 yorum", va="center")
    for source, target, count, width in ((b, x, 3, 2.4), (d, y, 1, 1.0)):
        ax.plot([source[0], target[0]], [source[1], target[1]],
                color=technical_color, linewidth=width, zorder=1)
        ax.text((source[0] + target[0]) / 2, source[1] + 0.1, f"{count} katkı", ha="center")
    ax.annotate(
        "", xy=d, xytext=b,
        arrowprops={"arrowstyle": "-", "linestyle": "--", "color": proposed_color,
                    "linewidth": 2, "shrinkA": 9, "shrinkB": 9,
                    "connectionstyle": "arc3,rad=0.5"},
    )

    for name, (node_x, node_y), marker, color in (
        ("Geliştirici A", a, "o", BLUE), ("Geliştirici B", b, "o", BLUE),
        ("Geliştirici C", c, "o", BLUE), ("Geliştirici D", d, "o", BLUE),
        ("Modül X", x, "s", AMBER), ("Modül Y", y, "s", AMBER),
    ):
        ax.scatter(node_x, node_y, s=150, marker=marker, color=color, zorder=3)
        ax.text(node_x, node_y - 0.22, name, ha="center", va="top")

    ax.legend(
        handles=[
            Line2D([], [], marker="o", linestyle="none", label="Geliştirici", color=BLUE),
            Line2D([], [], marker="s", linestyle="none", label="Modül", color=AMBER),
            Line2D([], [], marker=">", label="Yönlü PR yorumu", color=social_color),
            Line2D([], [], label="Geliştirici–modül katkısı", color=technical_color),
            Line2D([], [], linestyle="--", label="Önerilen iş birliği", color=proposed_color),
        ],
        loc="lower center", ncols=3, fontsize=9, frameon=False,
    )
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
            "Temsilî şema. Ok PR yorumunun yönünü, düz çizgi geliştirici–modül katkısını, "
            "kesik çizgi önerilen iş birliğini gösterir.",
        ),
    )

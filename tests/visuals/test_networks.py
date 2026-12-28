"""VisualBundle dosyalarının ve boş ağ davranışının kabul kontrolleri."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from contracts.types import GraphSnapshot, Metadata
from devrescue.analysis.metrics import compute_metrics
from devrescue.visuals.interactive import render_interactive_networks, render_network_preview
from devrescue.visuals.networks import render_networks

SNAPSHOT = GraphSnapshot(
    metadata=Metadata(
        run_id="visual-test",
        source_manifest_hash="",
        config_hash="",
        analysis_cutoff=datetime(2015, 12, 1, tzinfo=UTC),
        purpose="historical",
        status="ok",
    ),
    social_nodes=("dev:a", "dev:b", "dev:c"),
    social_edges=(
        {"src": "dev:a", "dst": "dev:b", "weight": 2},
        {"src": "dev:b", "dst": "dev:a", "weight": 3},
    ),
    technical_developers=("dev:a", "dev:b"),
    modules=("module:operators",),
    technical_edges=(
        {"developer_id": "dev:a", "module_id": "module:operators", "weight": 4},
    ),
)

EMPTY_SNAPSHOT = replace(
    SNAPSHOT,
    social_nodes=(), social_edges=(), technical_developers=(), modules=(), technical_edges=(),
)


class NetworkVisualTests(TestCase):
    def test_png_bundle_includes_three_images_and_explanatory_captions(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "graphs"
            visuals = render_networks(SNAPSHOT, compute_metrics(SNAPSHOT), output)
            self.assertEqual(visuals.metadata, SNAPSHOT.metadata)
            self.assertEqual(
                tuple(path.name for path in visuals.files),
                ("social_network.png", "technical_network.png", "network_schema.png"),
            )
            self.assertEqual(len(visuals.files), len(visuals.captions))
            self.assertIn("PR sahibine", visuals.captions[0])
            self.assertIn("modülleri", visuals.captions[1])
            for path in visuals.files:
                self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_png_bundle_can_render_empty_and_edgeless_snapshots(self):
        without_edges = replace(SNAPSHOT, social_edges=(), technical_edges=())
        for snapshot in (EMPTY_SNAPSHOT, without_edges):
            with self.subTest(nodes=snapshot.social_nodes), TemporaryDirectory() as directory:
                visuals = render_networks(snapshot, compute_metrics(snapshot), Path(directory))
                self.assertTrue(all(path.stat().st_size > 0 for path in visuals.files))

    @skipUnless(find_spec("pyvis"), "Etkileşimli HTML için PyVis gerekir.")
    def test_html_keeps_directions_and_bipartite_node_roles(self):
        with TemporaryDirectory() as directory:
            visuals = render_interactive_networks(
                SNAPSHOT, compute_metrics(SNAPSHOT), Path(directory)
            )
            social, technical = (path.read_text(encoding="utf-8") for path in visuals.files)
            directed_edges = json.loads(social.split("edges = new vis.DataSet(", 1)[1].split(");", 1)[0])
            self.assertEqual(
                {(edge["from"], edge["to"], edge["contributions"]) for edge in directed_edges},
                {("dev:a", "dev:b", 2), ("dev:b", "dev:a", 3)},
            )
            self.assertTrue(all(edge["arrows"]["to"]["enabled"] for edge in directed_edges))
            bipartite_nodes = json.loads(
                technical.split("nodes = new vis.DataSet(", 1)[1].split(");", 1)[0]
            )
            self.assertEqual(
                {(node["kind"], node["shape"]) for node in bipartite_nodes},
                {("Geliştirici", "dot"), ("Modül", "square")},
            )

    @skipUnless(find_spec("pyvis"), "Etkileşimli HTML için PyVis gerekir.")
    def test_combined_preview_keeps_both_graphs_and_real_edge_weights(self):
        with TemporaryDirectory() as directory:
            path = render_network_preview(SNAPSHOT, compute_metrics(SNAPSHOT), Path(directory))
            html = path.read_text(encoding="utf-8")
            marker = '<script type="application/json" id="embedded-graphs">'
            graphs = json.loads(html.split(marker, 1)[1].split("</script>", 1)[0])
            self.assertEqual(set(graphs), {"social", "technical"})
            self.assertEqual(
                [(edge["from"], edge["to"], edge["contributions"])
                 for edge in graphs["social"]["edges"]],
                [("dev:a", "dev:b", 2), ("dev:b", "dev:a", 3)],
            )
            self.assertEqual(graphs["technical"]["edges"][0]["contributions"], 4)
            self.assertEqual(
                {node["displayName"] for node in graphs["technical"]["nodes"]},
                {"a", "b", "operators"},
            )

"""VisualBundle dosyalarının ve boş ağ davranışının kabul kontrolleri."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

import pytest
from matplotlib.figure import Figure

from contracts.types import AsOfEventBundle, GraphSnapshot, Metadata
from devrescue.analysis.metrics import compute_metrics
from devrescue.visuals.interactive import main, render_interactive_networks, render_network_preview
from devrescue.visuals.networks import _representative_image, render_networks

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
            self.assertIn('data-window="H(C)', technical)
            bipartite_nodes = json.loads(
                technical.split("nodes = new vis.DataSet(", 1)[1].split(");", 1)[0]
            )
            self.assertEqual(
                {(node["kind"], node["shape"]) for node in bipartite_nodes},
                {("Geliştirici", "dot"), ("Modül", "square")},
            )

    def test_combined_preview_keeps_both_graphs_and_real_edge_weights(self):
        with TemporaryDirectory() as directory, patch.dict(
            "sys.modules", {"pyvis": None, "pyvis.network": None},
        ):
            path = render_network_preview(SNAPSHOT, compute_metrics(SNAPSHOT), Path(directory))
            html = path.read_text(encoding="utf-8")
            marker = '<script type="application/json" id="embedded-graphs">'
            graphs = json.loads(html.split(marker, 1)[1].split("</script>", 1)[0])
            self.assertEqual(set(graphs), {"social", "technical"})
            self.assertTrue(graphs["technical"]["window"].startswith("H(C)"))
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


def test_representative_schema_draws_four_developers_two_modules_and_a_distinct_proposal(tmp_path):
    with patch.object(Figure, "savefig", autospec=True) as savefig:
        _representative_image(tmp_path / "schema.png")
    axes = savefig.call_args.args[0].axes[0]
    names = {item.get_text() for item in axes.texts}
    assert {f"Geliştirici {letter}" for letter in "ABCD"} <= names
    assert {"Modül X", "Modül Y"} <= names
    legend = axes.get_legend()
    labels = [item.get_text() for item in legend.get_texts()]
    assert labels == ["Geliştirici", "Modül", "Yönlü PR yorumu", "Geliştirici–modül katkısı",
                      "Önerilen iş birliği"]
    assert legend.get_lines()[-1].get_linestyle() == "--"
    patches = [text.arrow_patch for text in axes.texts if getattr(text, "arrow_patch", None)]
    assert len(patches) == 2
    assert {patch.get_linestyle() for patch in patches} == {"solid", "--"}


@pytest.mark.parametrize("period, count", [("H", 2), ("R12", 1)])
def test_preview_cli_respects_config_paths_and_technical_period(tmp_path, monkeypatch, period, count):
    default_config = Path(__file__).resolve().parents[2] / "config" / "default.json"
    config = json.loads(default_config.read_text(encoding="utf-8"))
    config.update(project_root=".", sha_reference_dir="team-reference", artifact_dir="graphs-out")
    cutoff = datetime(2015, 8, 6, tzinfo=UTC)
    path = tmp_path / "custom.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    asof = AsOfEventBundle(
        metadata=replace(SNAPSHOT.metadata, analysis_cutoff=cutoff, purpose="asof"),
        developers=(), comments=(), module_map=(), quality={},
        contributions=tuple(
            {"commit_sha": str(year), "developer_id": "dev:a", "module_id": "module:operators",
             "committed_at": datetime(year, 8, 6, tzinfo=UTC), "has_main": True, "has_test": False}
            for year in (2013, 2014)
        ),
    )

    def configured_source(actual_config):
        assert actual_config.resolve("sha_reference_dir") == tmp_path / "team-reference"
        return asof

    monkeypatch.setattr("sys.argv", ["interactive", "--config", str(path), "--preview",
                                     "--technical-period", period])
    monkeypatch.setattr("devrescue.data.raw_io.load_events", configured_source)
    with patch("devrescue.data.asof.get_events_asof", return_value=asof) as asof_call:
        main()
    asof_call.assert_called_once_with(asof, cutoff)
    html = (tmp_path / "graphs-out/rxjava-interactive/DevRescue_RxJava_Aglari.html").read_text(
        encoding="utf-8"
    )
    graphs = json.loads(html.split('id="embedded-graphs">')[1].split("</script>")[0])
    assert graphs["social"]["window"].startswith("H(C)")
    assert graphs["technical"]["window"].startswith(f"{period}(C)")
    assert graphs["technical"]["edges"][0]["contributions"] == count
    if period == "R12":
        assert "2014-08-06T00:00:00Z" in graphs["technical"]["window"]

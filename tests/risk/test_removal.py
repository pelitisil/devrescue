"""KAB04 için elle doğrulanabilir ayrılma senaryoları."""

from dataclasses import replace
from datetime import UTC, datetime
from unittest import TestCase

from contracts.types import AnalysisContext, GraphSnapshot, Metadata
from devrescue.analysis.metrics import compute_metrics
from devrescue.risk.removal import simulate_removal

CUTOFF = datetime(2015, 9, 9, tzinfo=UTC)
R12_START = datetime(2014, 9, 9, tzinfo=UTC)
F6_START = datetime(2015, 3, 9, tzinfo=UTC)
METADATA = Metadata(
    run_id="kab04",
    source_manifest_hash="fixture",
    config_hash="fixture",
    analysis_cutoff=CUTOFF,
    purpose="analysis_context",
    status="ok",
    window_start=F6_START,
    window_end=CUTOFF,
)


def _technical_edge(developer: str, module: str, commits: int) -> dict:
    return {
        "developer_id": f"dev:{developer}",
        "module_id": f"module:{module}",
        "weight": commits,
    }


def _context(*technical_rows: dict) -> AnalysisContext:
    historical = GraphSnapshot(
        metadata=replace(METADATA, purpose="historical", window_start=None),
        social_nodes=("dev:a", "dev:b", "dev:c", "dev:isolated"),
        social_edges=(
            {"src": "dev:a", "dst": "dev:b", "weight": 2},
            {"src": "dev:b", "dst": "dev:a", "weight": 3},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
        ),
        technical_developers=("dev:a",),
        modules=("module:past",),
        technical_edges=(_technical_edge("a", "past", 40),),
    )
    technical = GraphSnapshot(
        metadata=replace(METADATA, purpose="technical_active", window_start=R12_START),
        social_nodes=(),
        social_edges=(),
        technical_developers=tuple(sorted({row["developer_id"] for row in technical_rows})),
        modules=tuple(sorted({row["module_id"] for row in technical_rows})),
        technical_edges=technical_rows,
    )
    ml = replace(technical, metadata=replace(METADATA, purpose="ml"))
    return AnalysisContext(
        metadata=METADATA,
        historical_snapshot=historical,
        technical_active_snapshot=technical,
        ml_snapshot=ml,
        history_social_pairs=frozenset({("dev:a", "dev:b"), ("dev:b", "dev:c")}),
        quality={},
        model_info={},
    )


class RemovalTests(TestCase):
    def test_social_counts_and_isolates_are_preserved_correctly(self):
        context = _context()
        result = simulate_removal(context, "dev:a")

        before_keys = ("node_count", "edge_count", "weak_component_count", "largest_component_size")
        self.assertEqual(tuple(result.before[key] for key in before_keys), (4, 3, 2, 3))
        self.assertEqual(tuple(result.after[key] for key in before_keys), (3, 1, 2, 2))
        self.assertAlmostEqual(result.before["density"], 3 / 12)
        self.assertAlmostEqual(result.after["density"], 1 / 6)
        self.assertTrue(result.before["developer_present"])
        self.assertFalse(result.after["developer_present"])
        metrics = compute_metrics(context.historical_snapshot)
        for key in (*before_keys, "density"):
            self.assertEqual(result.before[key], metrics.graph_summary[key])

        self.assertIn("dev:a", context.historical_snapshot.social_nodes)
        self.assertEqual(len(context.historical_snapshot.social_edges), 3)
        simulate_removal(context, "dev:b")
        self.assertEqual(simulate_removal(context, "dev:a"), result)

    def test_kab04_commit_share_and_technical_fragility(self):
        context = _context(
            _technical_edge("a", "m1", 8),
            _technical_edge("a", "m2", 8),
            _technical_edge("b", "m2", 2),
            _technical_edge("b", "m3", 3),
            _technical_edge("c", "m3", 2),
            _technical_edge("other", "unrelated", 1),
        )
        result = simulate_removal(context, "dev:a")

        self.assertEqual(
            [(row["module_id"], row["a_after"], row["R"]) for row in result.affected_modules],
            [("module:m1", 0, 1.0), ("module:m2", 1, 0.8)],
        )
        self.assertEqual(result.affected_modules[1]["K"], 10)
        self.assertEqual(result.affected_modules[1]["k"], 8)
        self.assertEqual(
            [(row["module_id"], row["a_before"], row["a_after"])
             for row in result.preexisting_fragile],
            [("module:m1", 1, 0), ("module:unrelated", 1, 1)],
        )
        self.assertFalse(result.affected_modules[0]["newly_fragile"])
        self.assertTrue(result.affected_modules[1]["newly_fragile"])
        self.assertEqual(result.after["technical"], {
            "module_count": 4,
            "zero_contributor_module_count": 1,
            "single_contributor_module_count": 2,
            "fragile_module_count": 3,
            "affected_module_count": 2,
            "affected_fragile_module_count": 2,
            "newly_fragile_module_count": 1,
        })

    def test_order_uses_r_before_alternatives_then_k_and_module_id(self):
        context = _context(
            _technical_edge("a", "high", 9), _technical_edge("b", "high", 1),
            _technical_edge("a", "medium", 8), _technical_edge("b", "medium", 1),
            _technical_edge("c", "medium", 1),
            _technical_edge("a", "tie-b", 7), _technical_edge("b", "tie-b", 3),
            _technical_edge("a", "tie-a", 7), _technical_edge("b", "tie-a", 3),
            _technical_edge("a", "tie-big", 14), _technical_edge("b", "tie-big", 6),
            _technical_edge("a", "tie-two", 21), _technical_edge("b", "tie-two", 5),
            _technical_edge("c", "tie-two", 4),
        )
        result = simulate_removal(context, "dev:a")
        self.assertEqual(
            [row["module_id"] for row in result.affected_modules],
            ["module:high", "module:medium", "module:tie-big",
             "module:tie-a", "module:tie-b", "module:tie-two"],
        )
        self.assertFalse(result.affected_modules[1]["fragile"])

    def test_technical_only_and_absent_developers_do_not_change_social_graph(self):
        context = _context(_technical_edge("other", "m1", 5))
        result = simulate_removal(context, "dev:other")
        self.assertFalse(result.before["developer_present"])
        for key in ("node_count", "edge_count", "weak_component_count", "largest_component_size"):
            self.assertEqual(result.before[key], result.after[key])
        self.assertEqual(result.affected_modules[0]["R"], 1.0)

        absent = simulate_removal(context, "dev:absent")
        self.assertEqual(absent.affected_modules, ())
        self.assertEqual(absent.after["technical"]["newly_fragile_module_count"], 0)

    def test_empty_social_graph_and_technical_coverage_warnings(self):
        context = _context()
        context = replace(
            context,
            historical_snapshot=replace(context.historical_snapshot, social_nodes=(), social_edges=()),
            technical_active_snapshot=replace(
                context.technical_active_snapshot,
                metadata=replace(
                    context.technical_active_snapshot.metadata,
                    status="partial",
                    warnings=("unresolved_technical_records",),
                ),
            ),
        )
        result = simulate_removal(context, "dev:a")
        self.assertEqual(result.after["node_count"], 0)
        self.assertEqual(result.after["largest_component_size"], 0)
        self.assertEqual(result.affected_modules, ())
        self.assertEqual(result.metadata.status, "partial")
        self.assertEqual(result.metadata.window_start, R12_START)
        self.assertEqual(result.metadata.window_end, CUTOFF)
        self.assertEqual(result.coverage_warnings, ("unresolved_technical_records",))

    def test_rejects_inconsistent_cutoff_and_nonpositive_technical_weight(self):
        context = _context()
        bad_snapshot = replace(
            context.technical_active_snapshot,
            metadata=replace(context.technical_active_snapshot.metadata, analysis_cutoff=F6_START),
        )
        with self.assertRaisesRegex(ValueError, "same UTC analysis cutoff"):
            simulate_removal(replace(context, technical_active_snapshot=bad_snapshot), "dev:a")
        with self.assertRaisesRegex(ValueError, "positive integers"):
            simulate_removal(_context(_technical_edge("a", "m1", 0)), "dev:a")


    def test_rejects_swapped_snapshot_purposes(self):
        context = _context()
        invalid = replace(context, historical_snapshot=context.technical_active_snapshot)
        with self.assertRaisesRegex(ValueError, "historical and technical_active"):
            simulate_removal(invalid, "dev:a")

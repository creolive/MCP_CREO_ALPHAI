"""BUG-373 / BUG-374 unit tests for trim GAP diagnostics and trim-quilt mirror guard."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from creo_mechdog import generic_bridge
from creo_mechdog.crosscad import CrossCADCompilationError, compile_sw_graph
from creo_mechdog.plan_mirror import (
    adapt_feature_mirrors,
    guard_surface_trim_quilt_label_mirrors,
)


def _sk_rect(sk_id: str = "sk_rect", cx: float = 0.05) -> dict:
    return {
        "id": sk_id,
        "type": "sketch",
        "ref": {"datum": "front"},
        "frame": {
            "origin": [0.0, 0.0, 0.0],
            "xdir": [1.0, 0.0, 0.0],
            "ydir": [0.0, 1.0, 0.0],
        },
        "profile": [{"kind": "rectangle", "cx": cx, "cy": 0.0, "width": 0.04, "height": 0.04}],
    }


def _sweep_graph_with_trim() -> dict:
    return {
        "schema_version": "crosscad-ir/1.2",
        "profile_version": "1.2.0",
        "extrude_direction_basis": "sketch_frame",
        "units": "meters",
        "nodes": [
            {
                "id": "sk_path",
                "type": "sketch",
                "ref": {"datum": "front"},
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [1.0, 0.0, 0.0],
                    "ydir": [0.0, 0.0, 1.0],
                },
                "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.08, "y2": 0.0}],
            },
            {
                "id": "sk_prof",
                "type": "sketch",
                "ref": {"datum": "right"},
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [0.0, 1.0, 0.0],
                    "ydir": [0.0, 0.0, 1.0],
                },
                "profile": [
                    {
                        "kind": "arc",
                        "cx": 0.0,
                        "cy": 0.0,
                        "x1": 0.0,
                        "y1": -0.01,
                        "x2": 0.0,
                        "y2": 0.01,
                        "dir": 1,
                    }
                ],
            },
            {
                "id": "surf_sw",
                "type": "surface_sweep",
                "sketch": "sk_prof",
                "path": "sk_path",
            },
            {
                "id": "sk_trim",
                "type": "sketch",
                "ref": {"datum": "top"},
                "profile": [{"kind": "line", "x1": 0.03, "y1": -0.05, "x2": 0.03, "y2": 0.05}],
            },
            {
                "id": "tr1",
                "type": "trim_surface",
                "trim_tool": "sk_trim",
                "keep_or_remove": "keep",
                "pick_points": [[0.02, 0.0, 0.0]],
            },
        ],
    }


class TrimSourceDiagnosticsTests(unittest.TestCase):
    def test_single_sweep_source_reports_type_not_uniqueness(self):
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(_sweep_graph_with_trim())
        gaps = [g for g in ctx.exception.gaps if g["node_id"] == "tr1"]
        self.assertEqual(len(gaps), 1)
        g = gaps[0]
        self.assertEqual(g["code"], "GAP_EXT_PRECONDITION_FAILED")
        self.assertIn("surface_sweep", g["message"])
        self.assertIn("outside the C1 planar trim subset", g["message"])
        self.assertNotIn("not unique", g["message"])
        self.assertIn("surface_trim", g["hint"])
        self.assertIn("surf_sw", g["hint"])
        self.assertIn("kept_quilt_id", g["hint"])
        self.assertFalse(ctx.exception.payload["native_called"])

    def test_multiple_prior_non_sketch_nodes_reports_non_unique_count(self):
        g = _sweep_graph_with_trim()
        nodes = g["nodes"]
        # Add a second independent planar surface before the trim.
        insert_at = next(i for i, n in enumerate(nodes) if n["id"] == "sk_trim")
        extra = [
            _sk_rect("sk_rect2", cx=0.2),
            {"id": "sf2", "type": "surface_planar", "sketch": "sk_rect2"},
        ]
        g["nodes"] = nodes[:insert_at] + extra + nodes[insert_at:]
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(g)
        gap = next(x for x in ctx.exception.gaps if x["node_id"] == "tr1")
        self.assertIn("not unique", gap["message"])
        self.assertIn("surf_sw", gap["message"])
        self.assertIn("sf2", gap["message"])
        self.assertIn("Multiple prior non-sketch nodes exist", gap["hint"])

    def test_valid_planar_sketch_trim_still_compiles(self):
        g = {
            "schema_version": "crosscad-ir/1.2",
            "profile_version": "1.2.0",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "nodes": [
                _sk_rect(),
                {"id": "sp", "type": "surface_planar", "sketch": "sk_rect"},
                {
                    "id": "cut_sk",
                    "type": "sketch",
                    "ref": {"datum": "front"},
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "line", "x1": 0.05, "y1": -0.05, "x2": 0.05, "y2": 0.05}],
                },
                {
                    "id": "tr",
                    "type": "trim_surface",
                    "trim_tool": "cut_sk",
                    "keep_or_remove": "keep",
                    "pick_points": [[0.04, 0.0, 0.0]],
                },
            ],
        }
        c = compile_sw_graph(g)
        trims = [o for o in c.operations if o["op"] == "surface_trim"]
        self.assertEqual(len(trims), 1)
        self.assertEqual(trims[0]["label"], "tr")


class SurfaceTrimMirrorGuardTests(unittest.TestCase):
    def _plan(self, mirror_ref: dict) -> list[dict]:
        return [
            {
                "op": "surface_trim",
                "label": "lens_trim",
                "target": {"kind": "quilt_feature", "label": "lens_surf"},
                "tool": {"kind": "datum_plane", "label": "FRONT"},
                "keep_near_point": [30.0, -22.0, 14.0],
            },
            {
                "op": "mirror",
                "label": "left_lens_mir",
                "plane": "YZ",
                "references": [mirror_ref],
            },
        ]

    def test_same_plan_quilt_feature_trim_label_rejected(self):
        plan = self._plan({"kind": "quilt_feature", "label": "lens_trim"})
        with self.assertRaises(ValueError) as ctx:
            guard_surface_trim_quilt_label_mirrors(plan)
        msg = str(ctx.exception)
        self.assertIn("kept_quilt_id", msg)
        self.assertIn("result_quilt_id", msg)
        self.assertIn("'kind':'quilt'", msg)
        self.assertIn("live-verified", msg)

    def test_same_plan_feature_trim_label_rejected_via_adapter(self):
        plan = self._plan({"kind": "feature", "label": "lens_trim"})
        with self.assertRaises(ValueError) as ctx:
            adapt_feature_mirrors(plan)
        self.assertIn("surface_trim", str(ctx.exception))

    def test_generic_bridge_submit_rejects_before_schema_and_native(self):
        plan = self._plan({"kind": "quilt_feature", "label": "lens_trim"})
        with patch("creo_mechdog.generic_bridge.validate_operations") as vop:
            with self.assertRaises(ValueError) as ctx:
                generic_bridge.submit(
                    operations=plan,
                    model_name="bug374_offline_preflight_probe",
                    verify_mode="final_reload",
                )
            self.assertFalse(vop.called)
        self.assertIn("kept_quilt_id", str(ctx.exception))

    def test_non_trim_quilt_feature_and_numeric_quilt_refs_pass(self):
        plan = [
            {"op": "surface_fill", "label": "fill_q", "sketch": "sk1"},
            {
                "op": "mirror",
                "label": "m1",
                "plane": "YZ",
                "references": [{"kind": "quilt_feature", "label": "fill_q"}],
            },
            {
                "op": "mirror",
                "label": "m2",
                "plane": "YZ",
                "references": [{"kind": "quilt", "id": 90}],
            },
            {
                "op": "mirror",
                "label": "m3",
                "plane": "YZ",
                "references": [{"kind": "quilt_feature", "label": "prior_job_q"}],
            },
        ]
        guard_surface_trim_quilt_label_mirrors(plan)
        out, ads = adapt_feature_mirrors(plan)
        self.assertEqual(out, plan)
        self.assertEqual(ads, [])

    def test_mirror_after_trim_not_same_label_or_before_trim_untouched(self):
        # Mirror label identical to trim label is invalid schema anyway, but guard
        # only cares about reference labels; mirror of unrelated label passes.
        plan = [
            {
                "op": "mirror",
                "label": "m_first",
                "plane": "YZ",
                "references": [{"kind": "quilt_feature", "label": "lens_trim"}],
            },
            {
                "op": "surface_trim",
                "label": "lens_trim",
                "target": {"kind": "quilt_feature", "label": "lens_surf"},
                "tool": {"kind": "datum_plane", "label": "FRONT"},
                "keep_near_point": [1.0, 2.0, 3.0],
            },
        ]
        guard_surface_trim_quilt_label_mirrors(plan)


if __name__ == "__main__":
    unittest.main()

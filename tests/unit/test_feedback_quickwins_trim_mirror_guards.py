"""BUG-373 / BUG-374 unit tests for trim GAP diagnostics and trim-quilt mirror guard."""

from __future__ import annotations

import ast
import re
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
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [1.0, 0.0, 0.0],
                    "ydir": [0.0, 0.0, -1.0],
                },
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
    def test_single_sweep_source_compiles_via_sketch_curtain(self):
        # BUG-380: freeform surface_sweep sheet + string trim_tool sketch now lowers to
        # native surface_trim via FEAT-241 curtain instead of GAP_EXT_PRECONDITION_FAILED.
        r = compile_sw_graph(_sweep_graph_with_trim())
        raw_trim = next(op for op in r.raw_operations if op.get("label") == "tr1")
        self.assertEqual(raw_trim["op"], "surface_trim")
        self.assertEqual(raw_trim["target"], {"kind": "quilt_feature", "label": "surf_sw"})
        self.assertEqual(raw_trim["tool"], {"kind": "sketch", "label": "sk_trim"})
        self.assertEqual(raw_trim["keep_near_point"], [20.0, 0.0, 0.0])
        # validate_operations expands the sketch curtain into <label>_curtain surface extrude.
        curtain = next(op for op in r.operations if op.get("label") == "tr1_curtain")
        self.assertEqual(curtain["op"], "extrude")
        self.assertEqual(curtain["mode"], "surface")
        expanded_trim = next(op for op in r.operations if op.get("label") == "tr1")
        self.assertEqual(expanded_trim["tool"], {"kind": "quilt_feature", "label": "tr1_curtain"})
        codes = [w["code"] for w in r.warnings]
        self.assertIn("TRIM_TOOL_AS_SKETCH_CURTAIN", codes)

    def test_multiple_live_sheets_require_explicit_surface_bodies_with_aligned_types(self):
        g = _sweep_graph_with_trim()
        nodes = g["nodes"]
        insert_at = next(i for i, n in enumerate(nodes) if n["id"] == "sk_trim")
        extra = [
            _sk_rect("sk_rect2", cx=0.2),
            {"id": "sf2", "type": "surface_planar", "sketch": "sk_rect2"},
        ]
        g["nodes"] = nodes[:insert_at] + extra + nodes[insert_at:]
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(g)
        self.assertFalse(ctx.exception.payload["native_called"])
        gap = next(x for x in ctx.exception.gaps if x["node_id"] == "tr1")
        self.assertEqual(gap["code"], "GAP_EXT_PRECONDITION_FAILED")
        self.assertIn("not unique", gap["message"])
        self.assertIn("surface_bodies", gap["hint"])
        m = re.search(r"nodes: (\[.*\]) of types (\[.*\])", gap["message"])
        self.assertIsNotNone(m)
        ids = ast.literal_eval(m.group(1))
        types = ast.literal_eval(m.group(2))
        self.assertEqual(ids, ["surf_sw", "sf2"])
        self.assertEqual(types, ["surface_sweep", "surface_planar"])
        self.assertEqual(len(ids), len(types))

        # Explicit surface_bodies removes the ambiguity and selects the target sheet.
        g2 = _sweep_graph_with_trim()
        nodes2 = g2["nodes"]
        insert_at2 = next(i for i, n in enumerate(nodes2) if n["id"] == "sk_trim")
        g2["nodes"] = nodes2[:insert_at2] + extra + nodes2[insert_at2:]
        for n in g2["nodes"]:
            if n["id"] == "tr1":
                n["surface_bodies"] = ["surf_sw"]
        r = compile_sw_graph(g2)
        raw_trim = next(op for op in r.raw_operations if op.get("label") == "tr1")
        self.assertEqual(raw_trim["target"], {"kind": "quilt_feature", "label": "surf_sw"})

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

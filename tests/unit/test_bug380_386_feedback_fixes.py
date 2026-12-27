# -*- coding: utf-8 -*-
"""Regression tests for 2026-12-27 sunglasses IR-direct / preview feedback (BUG-380~BUG-386)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from creo_mechdog import server as _server  # noqa: F401 - initialize facade before server_parts
from creo_mechdog.crosscad import CrossCADCompilationError, compile_sw_graph, validate_profile
from creo_mechdog.crosscad.compiler import (
    _prior_active_solid_bodies,
    _prior_solid_body_aliases,
)
from creo_mechdog.crosscad.sketch_map import map_sketch_profile
from creo_mechdog.crosscad.surface_exchange import SurfaceGap, resolve_trim_target_sheet_id
from creo_mechdog.schemas.export_import import JpegOptions
from creo_mechdog.server_parts.tools_model import (
    _IR_COMPACT_REJECTION_MAX_BYTES,
    _compact_ir_rejection_payload,
    _crosscad_package_route_info,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _frame(origin, xdir, ydir) -> dict:
    return {"origin": list(origin), "xdir": list(xdir), "ydir": list(ydir)}


XY = _frame([0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0])
XZ_TO_X = _frame([0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0])
YZ_AT_0 = _frame([0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0])


def _shift_frame(frame: dict, dx: float, dy: float, dz: float) -> dict:
    return {
        "origin": [frame["origin"][0] + dx, frame["origin"][1] + dy, frame["origin"][2] + dz],
        "xdir": list(frame["xdir"]),
        "ydir": list(frame["ydir"]),
    }


def _sweep_sheet_nodes(prefix: str, dz: float = 0.0) -> list[dict]:
    path_id = f"{prefix}_p"
    prof_id = f"{prefix}_s"
    surf_id = f"{prefix}_surf"
    return [
        {
            "id": path_id,
            "type": "sketch",
            "frame": _shift_frame(XZ_TO_X, 0.0, 0.0, dz),
            "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.06, "y2": 0.0}],
        },
        {
            "id": prof_id,
            "type": "sketch",
            "frame": _shift_frame(YZ_AT_0, 0.0, 0.0, dz),
            "profile": [
                {
                    "kind": "arc",
                    "cx": 0.0,
                    "cy": 0.0,
                    "x1": 0.0,
                    "y1": -0.012,
                    "x2": 0.0,
                    "y2": 0.012,
                    "dir": 1,
                }
            ],
        },
        {"id": surf_id, "type": "surface_sweep", "sketch": prof_id, "path": path_id},
    ]


def _nurbs_trim_sketch(sk_id: str, dx: float, z: float) -> dict:
    # Quadratic closed control polygon with explicit knots/degree.
    cps = [
        [0.012 + dx, 0.0],
        [0.024 + dx, 0.012],
        [0.036 + dx, 0.0],
        [0.024 + dx, -0.012],
    ]
    return {
        "id": sk_id,
        "type": "sketch",
        "frame": _frame([0.0, 0.0, z], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
        "profile": [
            {
                "kind": "spline",
                "control_points": cps,
                "knots": [0.0, 0.0, 0.0, 0.5, 1.0, 1.0, 1.0],
                "degree": 2,
            }
        ],
    }


class TestTrimSurfaceAndMirrorBodyGlassesPath(unittest.TestCase):
    """Exercises the exact C1 chokepoints reported on 2026-12-27 (problems 1, 2, 6, 7a)."""

    def _glasses_graph(self) -> dict:
        nodes: list[dict] = []
        nodes.extend(_sweep_sheet_nodes("vf", 0.0))
        nodes.append(_nurbs_trim_sketch("sk_frame_cut", 0.0, 0.0))
        nodes.append(
            {
                "id": "frame_outer_trim",
                "type": "trim_surface",
                "trim_tool": "sk_frame_cut",
                "keep_or_remove": "keep",
                "pick_points": [[0.03, 0.0, 0.0]],
            }
        )
        nodes.append(
            {
                "id": "frame_blank",
                "type": "thicken",
                "surface": "frame_outer_trim",
                "thickness": 0.0022,
                "side": "both",
                "merge_result": False,
            }
        )
        # Cut feature on the frame body; later combine names it as main_body.
        nodes.append(
            {
                "id": "sk_rim_cut",
                "type": "sketch",
                "frame": XY,
                "profile": [
                    {"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.01, "height": 0.01}
                ],
            }
        )
        nodes.append(
            {
                "id": "frame_rim",
                "type": "extrude",
                "operation": "cut",
                "sketch": "sk_rim_cut",
                "end": "blind",
                "depth": 0.01,
            }
        )
        # Independent temple slab + tool + combine(s) producing right_frame_half.
        nodes.append(
            {
                "id": "sk_temple",
                "type": "sketch",
                "frame": _frame([0.0, 0.05, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
                "profile": [
                    {"kind": "rectangle", "cx": 0.02, "cy": 0.0, "width": 0.03, "height": 0.01}
                ],
            }
        )
        nodes.append(
            {
                "id": "temple_slab",
                "type": "extrude",
                "operation": "boss",
                "sketch": "sk_temple",
                "end": "blind",
                "depth": 0.004,
                "merge_result": False,
            }
        )
        nodes.append(
            {
                "id": "right_frame_half",
                "type": "combine",
                "combine_type": "add",
                "main_body": "frame_rim",
                "tool_bodies": ["temple_slab"],
            }
        )
        # Mirror the frame body while it is the sole surviving solid body (left/right lens not created yet).
        nodes.append(
            {
                "id": "full_frame",
                "type": "mirror_body",
                "bodies": ["right_frame_half"],
                "merge_solids": True,
                "plane": {"datum": "front", "offset": 0.0},
            }
        )
        # Second sheet (lens) and its trim + thicken; lens_trim omits surface_bodies like feedback.
        nodes.extend(_sweep_sheet_nodes("vl", 0.09))
        nodes.append(_nurbs_trim_sketch("sk_lens_cut", 0.0, 0.09))
        nodes.append(
            {
                "id": "lens_trim",
                "type": "trim_surface",
                "trim_tool": "sk_lens_cut",
                "keep_or_remove": "keep",
                "pick_points": [[0.024, 0.0, 0.09]],
            }
        )
        nodes.append(
            {
                "id": "right_lens",
                "type": "thicken",
                "surface": "lens_trim",
                "thickness": 0.001,
                "side": "both",
                "merge_result": False,
            }
        )
        nodes.append(
            {
                "id": "left_lens",
                "type": "mirror_body",
                "bodies": ["right_lens"],
                "merge_solids": False,
                "plane": {"datum": "right", "offset": 0.0},
            }
        )
        return {
            "schema_version": "crosscad-ir/1.2",
            "profile_version": "1.2.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": nodes,
        }

    def test_l1_passes_and_c1_compiles_all_eight_nodes_end_to_end(self):
        g = self._glasses_graph()
        prof = validate_profile(g)
        self.assertTrue(prof.ok, prof.errors)
        c = compile_sw_graph(g)
        raw = c.raw_operations

        # 1) lens_trim implicit target picks visor_lens_surf (not thickened frame_outer_trim).
        lens_trim_ops = [op for op in raw if op.get("label") == "lens_trim"]
        self.assertEqual(len(lens_trim_ops), 1)
        lt = lens_trim_ops[0]
        self.assertEqual(lt["op"], "surface_trim")
        self.assertEqual(lt["target"], {"kind": "quilt_feature", "label": "vl_surf"})
        self.assertEqual(lt["tool"], {"kind": "sketch", "label": "sk_lens_cut"})
        self.assertEqual(lt["keep_near_point"], [24.0, 0.0, 90.0])

        # 2) left_lens thicken merge_solids=False deterministic replay:
        #    mirror upstream visor_lens_surf feature (never lens_trim label), mirrored trim
        #    sketch + mirrored keep point, symmetric thicken new_body=True.
        # Mathematical mirror structure assertions (sheet-op replay, not ProMirror quilt mirror).
        self.assertIn("left_lens", c.node_to_labels)
        for op in raw:
            if op.get("op") == "mirror":
                self.assertEqual(op.get("references"), [{"kind": "part"}])

        mirrored_trim = [
            op
            for op in raw
            if op.get("op") == "surface_trim"
            and op.get("label") not in ("lens_trim", "frame_outer_trim")
        ]
        self.assertEqual(len(mirrored_trim), 1)
        mt = mirrored_trim[0]
        self.assertEqual(mt["keep_near_point"], [-24.0, 0.0, 90.0])

        mir_sweep = next(
            op for op in raw if op.get("op") == "sweep" and op.get("label") == mt["target"]["label"]
        )
        self.assertEqual(mir_sweep["mode"], "surface")
        orig_sweep = next(
            op for op in raw if op.get("op") == "sweep" and op.get("label") == "vl_surf"
        )
        orig_traj = next(
            op
            for op in raw
            if op.get("op") == "sketch" and op.get("label") == orig_sweep["trajectory"]
        )
        mir_traj = next(
            op
            for op in raw
            if op.get("op") == "sketch" and op.get("label") == mir_sweep["trajectory"]
        )
        for oe, me in zip(orig_traj["entities"], mir_traj["entities"]):
            for key in ("start", "end"):
                if key in oe:
                    op_p, ox, oy = (
                        orig_traj["plane"]["origin"],
                        orig_traj["plane"]["u_axis"],
                        orig_traj["plane"]["v_axis"],
                    )
                    mp, mx, my = (
                        mir_traj["plane"]["origin"],
                        mir_traj["plane"]["u_axis"],
                        mir_traj["plane"]["v_axis"],
                    )
                    u, v = oe[key]
                    orig_w = [op_p[k] + u * ox[k] + v * oy[k] for k in range(3)]
                    um, vm = me[key]
                    mir_w = [mp[k] + um * mx[k] + vm * my[k] for k in range(3)]
                    self.assertAlmostEqual(mir_w[0], -orig_w[0], places=6)
                    self.assertAlmostEqual(mir_w[1], orig_w[1], places=6)
                    self.assertAlmostEqual(mir_w[2], orig_w[2], places=6)
        mir_sk_label = mt["tool"]["label"]
        mir_sk = next(
            op for op in raw if op.get("op") == "sketch" and op.get("label") == mir_sk_label
        )

        # Mathematical check: every mirrored sketch point in world mm equals reflection
        # across x=0 of corresponding original sketch point in world mm.
        orig_sk = next(n for n in g["nodes"] if n["id"] == "sk_lens_cut")
        orig_entities, orig_gaps, _ = map_sketch_profile(orig_sk["profile"], node_id="sk_lens_cut")
        self.assertFalse(orig_gaps)
        orig_ent = orig_entities[0]
        mir_ent = next(e for e in mir_sk["entities"] if e.get("degree") == orig_ent.get("degree"))
        for (u_o, v_o), (u_m, v_m) in zip(orig_ent["control_points"], mir_ent["control_points"]):
            # Local (u, v) -> world mm via plane origin + u*u_axis + v*v_axis.
            po, xo, yo = (
                orig_sk["frame"]["origin"],
                orig_sk["frame"]["xdir"],
                orig_sk["frame"]["ydir"],
            )
            o_ox = [po[k] * 1000.0 + u_o * xo[k] + v_o * yo[k] for k in range(3)]
            po_m, xo_m, yo_m = (
                mir_sk["plane"]["origin"],
                mir_sk["plane"]["u_axis"],
                mir_sk["plane"]["v_axis"],
            )
            o_m = [po_m[k] + u_m * xo_m[k] + v_m * yo_m[k] for k in range(3)]
            self.assertAlmostEqual(o_m[0], -o_ox[0], places=6)
            self.assertAlmostEqual(o_m[1], o_ox[1], places=6)
            self.assertAlmostEqual(o_m[2], o_ox[2], places=6)

        left_thicken = next(
            op for op in raw if op.get("op") == "thicken" and op.get("label") == "left_lens"
        )
        self.assertTrue(left_thicken["new_body"])
        self.assertEqual(left_thicken["side"], "symmetric")
        self.assertAlmostEqual(left_thicken["thickness"], 2.0, places=6)
        self.assertEqual(left_thicken["reference"]["label"], mt["label"])

        # 3) full_frame mirror_body(merge_solids=True) on combine survivor maps to whole-part
        #    mirror because tools were consumed and target body survives.
        ff_mirrors = [
            op
            for op in raw
            if op.get("op") == "mirror" and op.get("references") == [{"kind": "part"}]
        ]
        self.assertEqual(len(ff_mirrors), 1)
        self.assertEqual(ff_mirrors[0]["label"], "full_frame")

        # 4) Problem 7a: no CROSSCAD_BODY_LABEL_NOT_INDEPENDENT on cut label frame_rim.
        self.assertNotIn("CROSSCAD_BODY_LABEL_NOT_INDEPENDENT", [w["code"] for w in c.warnings])
        self.assertNotIn("kept_quilt_id", json.dumps(c.warnings))
        self.assertNotIn("never use whole-part mirror", json.dumps(c.warnings))

        # When another tracked independent body exists before a merge_solids=True combine
        # mirror, tracking reports concrete bodies instead of 'unknown'.
        g_multi = self._glasses_graph()
        idx_ff = next(i for i, n in enumerate(g_multi["nodes"]) if n["id"] == "full_frame")
        ff_node = g_multi["nodes"].pop(idx_ff)
        idx_rlens = next(i for i, n in enumerate(g_multi["nodes"]) if n["id"] == "right_lens")
        g_multi["nodes"].insert(idx_rlens + 1, ff_node)
        with self.assertRaises(CrossCADCompilationError) as mctx:
            compile_sw_graph(g_multi)
        m_gap = next(g for g in mctx.exception.gaps if g["node_id"] == "full_frame")
        self.assertNotIn("tracked_active_bodies=unknown", m_gap["message"])
        self.assertIn("right_lens", m_gap["message"])
        self.assertIn("Other active solid bodies exist", m_gap["hint"])

    def test_explicit_surface_bodies_non_sheet_target_fails_closed(self):
        # L1 rejects unknown surface_bodies refs offline without gaps or native calls.
        g = _simple_planar_trim_graph()
        g["nodes"][-1]["surface_bodies"] = ["nonexistent_sheet"]
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(g)
        self.assertFalse(ctx.exception.payload["native_called"])
        self.assertTrue(
            any("nonexistent_sheet" in err.get("message", "") for err in ctx.exception.errors)
        )

        # Direct C1 target resolver rejects non-sheet nodes explicitly.
        trim_node = {"id": "tr2", "type": "trim_surface", "surface_bodies": ["t_solid"]}
        prior = [
            {"id": "sp_plate", "type": "surface_planar", "sketch": "sk_plate"},
            {"id": "t_solid", "type": "thicken", "surface": "sp_plate", "thickness": 0.002},
        ]
        with self.assertRaises(SurfaceGap) as gap_ctx:
            resolve_trim_target_sheet_id(trim_node, prior)
        self.assertIn("non-sheet type", str(gap_ctx.exception))

    def test_prior_solid_body_aliases_tracks_combine_consumption_and_cut_aliases(self):
        prior = [
            {"id": "t_base", "type": "extrude", "operation": "boss", "merge_result": True},
            {"id": "cut_a", "type": "extrude", "operation": "cut"},
            {"id": "t_tool1", "type": "extrude", "operation": "boss", "merge_result": False},
            {"id": "t_tool2", "type": "extrude", "operation": "boss", "merge_result": False},
            {"id": "c1", "type": "combine", "main_body": "cut_a", "tool_bodies": ["t_tool1"]},
            {"id": "c2", "type": "combine", "main_body": "c1", "tool_bodies": ["t_tool2"]},
        ]
        aliases = _prior_solid_body_aliases(prior)
        self.assertIsNotNone(aliases)
        self.assertEqual(set(aliases), {"t_base"})
        self.assertTrue({"t_base", "cut_a", "c1", "c2"}.issubset(aliases["t_base"]))
        self.assertEqual(_prior_active_solid_bodies(prior), {"t_base"})

        # Unrelated combine tool or forward reference returns None (fail closed).
        bad = prior[:-1] + [
            {"id": "c2", "type": "combine", "main_body": "c1", "tool_bodies": ["missing"]}
        ]
        self.assertIsNone(_prior_solid_body_aliases(bad))


def _simple_planar_trim_graph() -> dict:
    return {
        "schema_version": "crosscad-ir/1.2",
        "profile_version": "1.2.0",
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "sk_plate",
                "type": "sketch",
                "frame": XY,
                "profile": [
                    {"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.06, "height": 0.04}
                ],
            },
            {"id": "sp_plate", "type": "surface_planar", "sketch": "sk_plate"},
            {
                "id": "sk_cut",
                "type": "sketch",
                "frame": XY,
                "profile": [{"kind": "line", "x1": 0.005, "y1": -0.03, "x2": 0.005, "y2": 0.03}],
            },
            {
                "id": "tr",
                "type": "trim_surface",
                "trim_tool": "sk_cut",
                "keep_or_remove": "keep",
                "pick_points": [[0.015, 0.0, 0.0]],
            },
        ],
    }


class TestNurbsKnotsNotIgnored(unittest.TestCase):
    def test_control_points_and_knots_take_precedence_and_infer_degree(self):
        profile = [
            {
                "kind": "spline",
                "control_points": [[0.0, 0.0], [0.01, 0.02], [0.02, 0.0]],
                "knots": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0],
                "points": [0.0, 0.0, 0.015, 0.015, 0.02, 0.0],
            }
        ]
        entities, gaps, warnings = map_sketch_profile(profile, node_id="sk")
        self.assertFalse(gaps)
        self.assertEqual(len(entities), 1)
        ent = entities[0]
        self.assertEqual(ent["type"], "b_spline")
        self.assertEqual(ent["degree"], 2)
        self.assertEqual(ent["knots"], [0.0, 0.0, 0.0, 1.0, 1.0, 1.0])
        self.assertIn("control_points", ent)
        self.assertNotIn("through_points", ent)
        self.assertIn("NURBS_KNOTS_PREFERRED_OVER_POINTS", [w["code"] for w in warnings])

    def test_inconsistent_knot_count_raises_explicit_gap_not_silent_fallback(self):
        profile = [
            {
                "kind": "spline",
                "control_points": [[0.0, 0.0], [0.01, 0.02], [0.02, 0.0]],
                "knots": [0.0, 0.0, 0.5, 1.0, 1.0],  # 5 knots for 3 cp -> degree 1 mismatch
                "degree": 2,
                "points": [0.0, 0.0, 0.02, 0.0],
            }
        ]
        entities, gaps, _ = map_sketch_profile(profile, node_id="sk")
        self.assertFalse(entities)
        self.assertTrue(any(g["code"] == "GAP_INVALID_NURBS_KNOTS" for g in gaps))


class TestCombineCutWarningAndCompactRejection(unittest.TestCase):
    def test_combine_cut_label_does_not_warn_body_label_not_independent(self):
        nodes = [
            {
                "id": "sk_b",
                "type": "sketch",
                "frame": XY,
                "profile": [
                    {"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.06, "height": 0.06}
                ],
            },
            {
                "id": "b_base",
                "type": "extrude",
                "operation": "boss",
                "sketch": "sk_b",
                "end": "blind",
                "depth": 0.01,
            },
            {
                "id": "sk_c",
                "type": "sketch",
                "frame": _frame([0.0, 0.0, 0.01], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
                "profile": [
                    {"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.02, "height": 0.02}
                ],
            },
            {
                "id": "cut_c",
                "type": "extrude",
                "operation": "cut",
                "sketch": "sk_c",
                "end": "blind",
                "depth": 0.005,
            },
            {
                "id": "sk_t",
                "type": "sketch",
                "frame": _frame([0.03, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
                "profile": [
                    {"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.01, "height": 0.01}
                ],
            },
            {
                "id": "b_tool",
                "type": "extrude",
                "operation": "boss",
                "sketch": "sk_t",
                "end": "blind",
                "depth": 0.01,
                "merge_result": False,
            },
            {
                "id": "comb1",
                "type": "combine",
                "combine_type": "add",
                "main_body": "cut_c",
                "tool_bodies": ["b_tool"],
            },
        ]
        g = {
            "schema_version": "crosscad-ir/1.2",
            "profile_version": "1.2.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": nodes,
        }
        self.assertTrue(validate_profile(g).ok)
        c = compile_sw_graph(g)
        self.assertNotIn("CROSSCAD_BODY_LABEL_NOT_INDEPENDENT", [w["code"] for w in c.warnings])

    def test_compact_keeps_up_to_8_full_messages_and_enriches_compatibility(self):
        gaps = [
            {
                "code": "GAP_UNSUPPORTED_SUBMODE",
                "node_id": f"n{i}",
                "node_type": "trim_surface",
                "message": f"Trim GAP {i} message detail: " + ("曲面目标与保留点说明" * 12),
                "hint": "H" * 700,
            }
            for i in range(4)
        ]
        compat = [
            {
                "node_id": f"n{i}",
                "node_type": "trim_surface",
                "status": "gap",
                "reason_code": "GAP_UNSUPPORTED_SUBMODE",
                "hint": "COMPAT_HINT_" + ("x" * 800),
            }
            for i in range(4)
        ] + [
            {"node_id": f"ok{i}", "node_type": "extrude", "status": "compiled", "hint": None}
            for i in range(20)
        ]
        payload = {
            "status": "rejected",
            "error_code": "CROSSCAD_GAP_REJECTED",
            "message": "SW graph rejected offline (4 GAP(s)); zero Creo calls made.",
            "gaps": gaps,
            "compatibility": compat,
            "warnings": [],
            "native_called": False,
        }
        orig_hint_0 = gaps[0]["hint"]
        compact = _compact_ir_rejection_payload(payload, response_detail="compact")
        self.assertEqual(len(compact["gaps"]), 4)
        self.assertEqual(compact["truncated_gap_count"], 0)
        for i, g_item in enumerate(compact["gaps"]):
            self.assertEqual(g_item["message"], gaps[i]["message"])
            self.assertEqual(g_item["node_id"], f"n{i}")

        gap_compat = (
            [e for e in compact["compatibility"] if e.get("status") == "gap"]
            if "compatibility" in compact
            else []
        )
        if "compatibility" in compact:
            self.assertEqual(len(gap_compat), 4)
            for i, ce in enumerate(gap_compat):
                self.assertEqual(ce.get("message"), gaps[i]["message"])
                self.assertEqual(ce.get("node_id"), f"n{i}")
                self.assertNotIn("hint", ce)
        size = len(json.dumps(compact, ensure_ascii=False).encode("utf-8"))
        self.assertLess(size, _IR_COMPACT_REJECTION_MAX_BYTES)
        self.assertEqual(gaps[0]["hint"], orig_hint_0)  # input payload not mutated

    def test_crosscad_package_route_info_detects_manifest_and_stages(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            parts = root / "parts"
            parts.mkdir()
            (root / "manifest.json").write_text(
                json.dumps(
                    {
                        "package_schema": "crosscad-package/1",
                        "conformance_level": "L2",
                        "creo_ir_direct_supported": False,
                        "recommended_route": "native_stages",
                    }
                ),
                encoding="utf-8",
            )
            ir_path = parts / "lens.ir.json"
            ir_path.write_text('{"nodes": []}', encoding="utf-8")
            stages_path = parts / "lens.stages.json"
            stages_path.write_text(
                json.dumps({"schema": "mechdog-native-stages/1", "stages": []}), encoding="utf-8"
            )

            info = _crosscad_package_route_info(str(ir_path))
            self.assertEqual(info["manifest_recommended_route"], "native_stages")
            self.assertFalse(info["manifest_creo_ir_direct_supported"])
            self.assertEqual(Path(info["native_stages_file"]).resolve(), stages_path.resolve())
            self.assertIn("creo_execute_plan", info["package_route_hint"])
            self.assertIn("final_reload", info["package_route_hint"])
            self.assertIn("Never rewrite node geometry/topology", info["package_route_hint"])


class TestSkillAndJpegContract(unittest.TestCase):
    def test_skill_docs_have_package_mode_thicken_formula_and_no_bad_mirror_examples(self):
        skill_dir = REPO_ROOT / ".agents" / "skills" / "creo-modeling"
        skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("crosscad-package/1", skill_text)
        self.assertIn("mechdog-native-stages/1", skill_text)
        self.assertIn("PLAN_FILE_NOT_ARRAY", skill_text)
        self.assertIn("native_stages_file", skill_text)
        self.assertIn("package_route_hint", skill_text)
        self.assertIn("README_REBUILD.md", skill_text)
        self.assertNotIn("mirror(scope=", skill_text)

        ci_text = (skill_dir / "references" / "crosscad_interop.md").read_text(encoding="utf-8")
        self.assertIn('2.0 if side == "both" else 1.0', ci_text)
        self.assertIn("README_REBUILD.md", ci_text)
        self.assertIn("PLAN_FILE_NOT_ARRAY", ci_text)
        self.assertNotIn('mirror(scope="part"', ci_text)

        sweep_text = (skill_dir / "references" / "sweep.md").read_text(encoding="utf-8")
        self.assertIn("法向", sweep_text)
        self.assertIn('references":[{"kind":"part"}]', sweep_text)

        lessons_text = (skill_dir / "references" / "lessons.md").read_text(encoding="utf-8")
        self.assertNotIn('比 `mirror(kind="body")` 更稳', lessons_text)

    def test_jpeg_options_fit_scope_and_native_preview_h_source_guards(self):
        default_opts = JpegOptions(fit="tight").model_dump()
        self.assertEqual(default_opts.get("fit"), "tight")
        self.assertNotIn("fit_scope", default_opts)

        all_opts = JpegOptions(fit="tight", fit_scope="all_geometry").model_dump()
        self.assertEqual(all_opts.get("fit_scope"), "all_geometry")

        with self.assertRaises(Exception):
            JpegOptions(fit="tight", fit_scope="bad_scope")  # type: ignore[arg-type]

        preview_h = (REPO_ROOT / "native" / "preview.h").read_text(encoding="utf-8")
        self.assertIn("solid_bounds::scan_part", preview_h)
        self.assertIn("viewport_bbox_basis", preview_h)
        self.assertIn("hidden_curve_features", preview_h)
        self.assertIn("PRO_FEATURE, &fmi", preview_h)
        dispatch_cpp = (REPO_ROOT / "native" / "generic_dispatch.cpp").read_text(encoding="utf-8")
        self.assertIn("jpeg_options.fit_scope", dispatch_cpp)


if __name__ == "__main__":
    unittest.main()

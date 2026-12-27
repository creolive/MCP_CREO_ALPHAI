"""FEAT-260 / FEAT-261 unit tests for surface_sweep open-chain and mirror_body C1 lowering."""

from __future__ import annotations

import unittest

from creo_mechdog.crosscad import CrossCADCompilationError, compile_sw_graph, validate_profile


def _glasses_like_sweep_graph() -> dict:
    return {
        "schema_version": "crosscad-ir/1.2",
        "extrude_direction_basis": "sketch_frame",
        "units": "meters",
        "nodes": [
            {
                "id": "sk_path",
                "type": "sketch",
                "ref": {"datum": "top"},
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [1.0, 0.0, 0.0],
                    "ydir": [0.0, 0.0, -1.0],
                },
                "profile": [
                    {
                        "kind": "arc",
                        "cx": 0.0,
                        "cy": 0.132665,
                        "x1": 0.0,
                        "y1": -0.017335,
                        "x2": 0.048266,
                        "y2": -0.009358,
                        "dir": 1,
                    },
                    {
                        "kind": "arc",
                        "cx": 0.037004,
                        "cy": 0.023781,
                        "x1": 0.048266,
                        "y1": -0.009358,
                        "x2": 0.071974,
                        "y2": 0.022331,
                        "dir": 1,
                    },
                    {"kind": "line", "x1": 0.071974, "y1": 0.022331, "x2": 0.0725, "y2": 0.034},
                ],
            },
            {
                "id": "sk_prof",
                "type": "sketch",
                "ref": {"datum": "right"},
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [0.0, 0.0, -1.0],
                    "ydir": [0.0, 1.0, 0.0],
                },
                "profile": [
                    {
                        "kind": "arc",
                        "cx": 0.035943,
                        "cy": -0.013653,
                        "x1": -0.017335,
                        "y1": 0.0,
                        "x2": -0.005335,
                        "y2": -0.05,
                        "dir": 1,
                    }
                ],
            },
            {"id": "sw1", "type": "surface_sweep", "sketch": "sk_prof", "path": "sk_path"},
        ],
    }


def _sk(sid: str, cx: float = 0.01) -> dict:
    return {
        "id": sid,
        "type": "sketch",
        "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
        "profile": [{"kind": "rectangle", "cx": cx, "cy": 0.0, "width": 0.02, "height": 0.01}],
    }


class SurfaceSweepOpenChainTests(unittest.TestCase):
    def test_compiles_glasses_multisegment_path_arc_section(self):
        g = _glasses_like_sweep_graph()
        self.assertTrue(validate_profile(g).ok)
        c = compile_sw_graph(g)
        sweep = next(o for o in c.operations if o["op"] == "sweep")
        self.assertEqual(sweep["label"], "sw1")
        self.assertEqual(sweep["mode"], "surface")
        self.assertEqual(sweep["trajectory"], "sk_path")
        self.assertEqual(sweep["trajectory_start"], "start")
        self.assertEqual(sweep["profile_frame"]["u_axis"], [0.0, 0.0, -1.0])
        self.assertEqual(sweep["profile_frame"]["v_axis"], [0.0, 1.0, 0.0])
        self.assertEqual(len(sweep["profile"]), 1)
        # Arc center placed relative to trajectory start (matches verified plan_01).
        self.assertAlmostEqual(sweep["profile"][0]["center"][0], 53.27806354001473, places=6)
        self.assertAlmostEqual(sweep["profile"][0]["center"][1], -13.65326475039647, places=6)
        self.assertAlmostEqual(sweep["profile"][0]["radius"], 54.999669934630205, places=6)
        codes = [w["code"] for w in c.warnings]
        self.assertIn("INLINE_OPEN_CHAIN_SWEEP_SECTION", codes)
        self.assertNotIn("INLINE_SWEEP_SECTION", codes)

    def test_two_segment_line_arc_profile_names_and_connection(self):
        g = _glasses_like_sweep_graph()
        g["nodes"][1]["profile"] = [
            {"kind": "line", "x1": -0.017335, "y1": 0.0, "x2": -0.01, "y2": -0.01},
            {
                "kind": "arc",
                "cx": 0.005,
                "cy": -0.01,
                "x1": -0.01,
                "y1": -0.01,
                "x2": 0.005,
                "y2": -0.025,
                "dir": -1,
            },
        ]
        c = compile_sw_graph(g)
        sweep = next(o for o in c.operations if o["op"] == "sweep")
        self.assertEqual(len(sweep["profile"]), 2)
        self.assertEqual([p["name"] for p in sweep["profile"]], ["p1", "p2"])
        self.assertEqual(sweep["profile"][0]["type"], "line")
        self.assertEqual(sweep["profile"][1]["type"], "arc")

    def test_legacy_circle_z_line_path_unchanged(self):
        g = {
            "schema_version": "crosscad-ir/1.1",
            "units": "meters",
            "nodes": [
                {
                    "id": "rail",
                    "type": "sketch",
                    "frame": {"origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 0, 1]},
                    "profile": [{"kind": "line", "x1": 0, "y1": 0, "x2": 0, "y2": 0.03}],
                },
                {
                    "id": "ring",
                    "type": "sketch",
                    "frame": {"origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 1, 0]},
                    "profile": [{"kind": "circle", "cx": 0, "cy": 0, "radius": 0.01}],
                },
                {"id": "sw", "type": "surface_sweep", "sketch": "ring", "path": "rail"},
            ],
        }
        c = compile_sw_graph(g)
        sweep = next(o for o in c.operations if o["op"] == "sweep")
        self.assertEqual(sweep["profile"][0]["radius"], 10)
        self.assertNotIn("trajectory_start", sweep)
        self.assertIn("INLINE_SWEEP_SECTION", [w["code"] for w in c.warnings])

    def assert_gap(self, g: dict, msg_part: str):
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(g)
        e = ctx.exception
        self.assertFalse(e.payload["native_called"])
        self.assertEqual(e.code, "CROSSCAD_GAP_REJECTED")
        self.assertTrue(any(msg_part in gap["message"] for gap in e.gaps), e.gaps)
        self.assertTrue(e.gaps[0]["hint"])

    def test_rejects_closed_path_loop(self):
        g = _glasses_like_sweep_graph()
        g["nodes"][0]["profile"] = [
            {"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.03, "y2": 0.0},
            {"kind": "line", "x1": 0.03, "y1": 0.0, "x2": 0.03, "y2": 0.03},
            {"kind": "line", "x1": 0.03, "y1": 0.03, "x2": 0.0, "y2": 0.0},
        ]
        self.assert_gap(g, "Closed path chain")

    def test_rejects_disconnected_path(self):
        g = _glasses_like_sweep_graph()
        g["nodes"][0]["profile"].append(
            {"kind": "line", "x1": 0.2, "y1": 0.2, "x2": 0.25, "y2": 0.2}
        )
        self.assert_gap(g, "Disconnected path chain")

    def test_rejects_non_normal_profile_plane(self):
        g = _glasses_like_sweep_graph()
        # Make profile sketch on XY plane (normal +Z) while path start tangent is +X.
        g["nodes"][1]["frame"] = {
            "origin": [0.0, 0.0, 0.0],
            "xdir": [1.0, 0.0, 0.0],
            "ydir": [0.0, 1.0, 0.0],
        }
        self.assert_gap(g, "Profile plane is not normal to the path start tangent")


class MirrorBodyC1Tests(unittest.TestCase):
    def _compile(self, nodes):
        g = {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "nodes": nodes,
        }
        return compile_sw_graph(g)

    def _gap(self, nodes):
        g = {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "nodes": nodes,
        }
        self.assertTrue(validate_profile(g).ok, validate_profile(g).errors)
        with self.assertRaises(CrossCADCompilationError) as ctx:
            compile_sw_graph(g)
        self.assertEqual(ctx.exception.code, "CROSSCAD_GAP_REJECTED")
        self.assertFalse(ctx.exception.payload["native_called"])
        return ctx.exception.gaps[0]

    def test_replay_merge_solids_true_maps_feature_mirror(self):
        c = self._compile(
            [
                _sk("s1"),
                {
                    "id": "b1",
                    "type": "extrude",
                    "operation": "boss",
                    "sketch": "s1",
                    "depth": 0.02,
                    "end": "blind",
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["b1"],
                    "merge_solids": True,
                },
            ]
        )
        m = next(o for o in c.operations if o["op"] == "mirror")
        self.assertEqual(m["references"], [{"kind": "feature", "label": "b1"}])
        self.assertTrue(m["keep_original"])
        self.assertIn("CROSSCAD_MIRROR_BODY_FEATURE_REPLAY", [w["code"] for w in c.warnings])

    def test_replay_merge_solids_false_maps_independent_feature_mirror(self):
        c = self._compile(
            [
                _sk("s1"),
                {
                    "id": "b1",
                    "type": "extrude",
                    "operation": "boss",
                    "sketch": "s1",
                    "depth": 0.02,
                    "end": "blind",
                    "merge_result": False,
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["b1"],
                    "merge_solids": False,
                },
            ]
        )
        m = next(o for o in c.operations if o["op"] == "mirror")
        self.assertEqual(m["references"], [{"kind": "feature", "label": "b1"}])
        self.assertIn("CROSSCAD_MIRROR_BODY_REPLAY_NEW_BODY", [w["code"] for w in c.warnings])

    def test_sole_active_thicken_body_merge_maps_whole_part_mirror(self):
        c = self._compile(
            [
                _sk("s1"),
                {"id": "sf", "type": "surface_planar", "sketch": "s1"},
                {
                    "id": "t1",
                    "type": "thicken",
                    "surface": "sf",
                    "thickness": 0.002,
                    "side": "both",
                    "merge_result": False,
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right", "offset": 0.0},
                    "bodies": ["t1"],
                    "merge_solids": True,
                },
            ]
        )
        m = next(o for o in c.operations if o["op"] == "mirror")
        self.assertEqual(m["references"], [{"kind": "part"}])
        self.assertIn("CROSSCAD_MIRROR_BODY_WHOLE_PART_MERGE", [w["code"] for w in c.warnings])

    def test_thicken_merge_solids_false_lowers_to_deterministic_replay(self):
        # BUG-381: symmetric independent thicken mirrored without merging lowers to
        # upstream surface feature mirror + thicken(new_body=True), never quilt id of trim.
        c = self._compile(
            [
                _sk("s1"),
                {"id": "sf", "type": "surface_planar", "sketch": "s1"},
                {
                    "id": "t1",
                    "type": "thicken",
                    "surface": "sf",
                    "thickness": 0.002,
                    "side": "both",
                    "merge_result": False,
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["t1"],
                    "merge_solids": False,
                },
            ]
        )
        self.assertNotIn("mirror", [op.get("op") for op in c.raw_operations])
        fills = [op for op in c.raw_operations if op.get("op") == "surface_fill"]
        self.assertEqual(len(fills), 2)
        mir_fill = next(op for op in fills if op.get("label") != "sf")
        mir_sk = next(
            op
            for op in c.raw_operations
            if op.get("op") == "sketch" and op.get("label") == mir_fill["sketch"]
        )
        self.assertEqual(mir_sk["plane"]["origin"], [0.0, 0.0, 0.0])
        mirrored_thicken = next(
            op for op in c.raw_operations if op.get("op") == "thicken" and op.get("label") == "mb"
        )
        self.assertTrue(mirrored_thicken["new_body"])
        self.assertEqual(mirrored_thicken["side"], "symmetric")
        self.assertAlmostEqual(mirrored_thicken["thickness"], 4.0, places=6)
        self.assertEqual(
            mirrored_thicken["reference"], {"kind": "quilt_feature", "label": mir_fill["label"]}
        )
        self.assertIn("CROSSCAD_MIRROR_BODY_THICKEN_REPLAY", [w["code"] for w in c.warnings])
        self.assertNotIn("kept_quilt_id", str(c.warnings))

    def test_thicken_merge_solids_false_still_fail_closed_for_onesided_or_merged_source(self):
        for extra_t1, expected_frag in (
            ({"side": "side1", "merge_result": False}, "one-sided"),
            ({"side": "both", "merge_result": True}, "independent body"),
        ):
            nodes = [
                _sk("s1"),
                {"id": "sf", "type": "surface_planar", "sketch": "s1"},
                {"id": "t1", "type": "thicken", "surface": "sf", "thickness": 0.002, **extra_t1},
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["t1"],
                    "merge_solids": False,
                },
            ]
            with self.assertRaises(CrossCADCompilationError) as ctx:
                compile_sw_graph(
                    {
                        "schema_version": "crosscad-ir/1.2",
                        "extrude_direction_basis": "sketch_frame",
                        "units": "meters",
                        "nodes": nodes,
                    }
                )
            self.assertFalse(ctx.exception.payload["native_called"])
            gap = next(g for g in ctx.exception.gaps if g["node_id"] == "mb")
            self.assertIn(expected_frag, gap["message"] + gap["hint"])
            self.assertNotIn("never use whole-part mirror", gap["hint"])
            self.assertNotIn("kept_quilt_id", gap["hint"])

    def test_two_independent_bodies_never_use_part_mirror_for_combine_target(self):
        gap = self._gap(
            [
                _sk("s1"),
                {"id": "sf1", "type": "surface_planar", "sketch": "s1"},
                {
                    "id": "t1",
                    "type": "thicken",
                    "surface": "sf1",
                    "thickness": 0.002,
                    "side": "both",
                    "merge_result": False,
                },
                _sk("s2", 0.08),
                {"id": "sf2", "type": "surface_planar", "sketch": "s2"},
                {
                    "id": "t2",
                    "type": "thicken",
                    "surface": "sf2",
                    "thickness": 0.002,
                    "side": "both",
                    "merge_result": False,
                },
                _sk("s3", 0.16),
                {"id": "sf3", "type": "surface_planar", "sketch": "s3"},
                {
                    "id": "t3",
                    "type": "thicken",
                    "surface": "sf3",
                    "thickness": 0.002,
                    "side": "both",
                    "merge_result": False,
                },
                {
                    "id": "cb",
                    "type": "combine",
                    "combine_type": "common",
                    "main_body": "t1",
                    "tool_bodies": ["t2"],
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["t1"],
                    "merge_solids": True,
                },
            ]
        )
        self.assertEqual(gap["code"], "GAP_UNSUPPORTED_SUBMODE")

    def test_bodies_list_length_gt_one_rejected(self):
        gap = self._gap(
            [
                _sk("s1"),
                {
                    "id": "b1",
                    "type": "extrude",
                    "operation": "boss",
                    "sketch": "s1",
                    "depth": 0.02,
                    "end": "blind",
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["b1", "b1"],
                    "merge_solids": True,
                },
            ]
        )
        self.assertIn("one body node id", gap["message"])

    def test_merge_solids_non_bool_fails_profile(self):
        g = {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "nodes": [
                _sk("s1"),
                {
                    "id": "b1",
                    "type": "extrude",
                    "operation": "boss",
                    "sketch": "s1",
                    "depth": 0.02,
                    "end": "blind",
                },
                {
                    "id": "mb",
                    "type": "mirror_body",
                    "plane": {"datum": "right"},
                    "bodies": ["b1"],
                    "merge_solids": "yes",
                },
            ],
        }
        report = validate_profile(g)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("merge_solids" in str(e) for e in report.errors),
            report.errors,
        )


if __name__ == "__main__":
    unittest.main()

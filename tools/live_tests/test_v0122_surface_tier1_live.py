"""Creo 10 live acceptance tests for v0.122.0 Tier-1 surface & quilt editing.

Covers:
1. surface_extend ('same' and 'tangent' on R=20 quarter-cylinder quilt)
2. delete_body (multi-body solid 2 -> 1 active body, exact remaining volume)
3. delete_quilt (dual-quilt part -> target stripped to 0 faces / 0.0 mm2)
4. surface_boundary_fill Fail-Closed gate (pre-submission rejection with probe evidence)
5. extrude(mode='surface') with draft_angle=10.0, start_offset=5.0, and to_surface
6. CrossCAD C1 via creo_execute_ir: cascaded trim_surface -> trim_surface -> thicken,
   plus surface_cut and var_fillet
7. End-to-end compound freeform surface part: surface extrude (draft) -> surface_extend
   -> cascaded surface_trim -> thicken -> delete_quilt (helper quilt removed)

Every mutating scenario asserts saved_file_reloaded_and_verified=True.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from creo_mechdog import bridge, generic_bridge, server


def wait_ready(timeout: float = 120.0) -> dict:
    async def _poll() -> dict:
        deadline = time.time() + timeout
        first = True
        while time.time() < deadline:
            res = await server.creo_startup_status(retry=first)
            first = False
            state = res.get("state")
            if state == "ready":
                return res
            if state in ("failed", "error") and not res.get("coordinator_running"):
                raise RuntimeError(f"Startup failed: {res}")
            await asyncio.sleep(2.0)
        raise TimeoutError("Timed out waiting for Creo startup ready")

    return asyncio.run(_poll())


def run_plan(model_name: str, operations: list[dict]) -> tuple[dict, dict, dict]:
    accepted = generic_bridge.submit(
        operations=operations,
        model_name=model_name,
        verify_mode="final_reload",
        replace_if_exists=True,
    )
    jid = accepted["job_id"]
    deadline = time.time() + 180.0
    while time.time() < deadline:
        st = bridge.get_job(jid)
        if st.get("status") in ("succeeded", "failed", "unknown"):
            nr_p = bridge.job_path(jid) / "native_result.json"
            nr = json.loads(nr_p.read_text(encoding="utf-8")) if nr_p.is_file() else {}
            insp = nr.get("inspection") or {}
            return st, nr, insp
        time.sleep(0.5)
    raise TimeoutError(f"Job {jid} timed out")


def run_ir(model_name: str, graph: dict) -> tuple[dict, dict, dict]:
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", encoding="utf-8", delete=False
    ) as tmp:
        json.dump(graph, tmp, ensure_ascii=False)
        ir_path = tmp.name
    try:
        res = asyncio.run(
            server.creo_execute_ir(
                ir_file=ir_path,
                model_name=model_name,
                verify_mode="final_reload",
                replace_if_exists=True,
            )
        )
        if hasattr(res, "is_error") or hasattr(res, "isError"):
            is_err = bool(getattr(res, "is_error", getattr(res, "isError", False)))
            text = res.content[0].text if getattr(res, "content", None) else str(res)
            if is_err:
                raise RuntimeError(f"creo_execute_ir failed: {text}")
            res = json.loads(text)
        elif isinstance(res, dict) and res.get("isError"):
            raise RuntimeError(f"creo_execute_ir failed: {res}")
        jid = res["job_id"]
        deadline = time.time() + 180.0
        while time.time() < deadline:
            st = bridge.get_job(jid)
            if st.get("status") in ("succeeded", "failed", "unknown"):
                nr_p = bridge.job_path(jid) / "native_result.json"
                nr = json.loads(nr_p.read_text(encoding="utf-8")) if nr_p.is_file() else {}
                insp = nr.get("inspection") or {}
                return st, nr, insp
            time.sleep(0.5)
        raise TimeoutError(f"IR job {jid} timed out")
    finally:
        Path(ir_path).unlink(missing_ok=True)


def op_by_label(nr: dict, label: str) -> dict:
    for op in nr.get("operations", []):
        if op.get("label") == label:
            return op
    raise KeyError(f"Operation label {label!r} not found in native_result")


def assert_reloaded(label: str, st: dict, nr: dict) -> None:
    if st.get("status") != "succeeded":
        raise AssertionError(f"[{label}] failed: {st.get('message')}")
    if nr.get("saved_file_reloaded_and_verified") is not True:
        raise AssertionError(f"[{label}] saved_file_reloaded_and_verified != True")


def main() -> None:
    t0 = time.time()
    wait_ready()
    worker_exe = ROOT / "build" / "creo_worker.exe"
    worker_sha = (
        hashlib.sha256(worker_exe.read_bytes()).hexdigest() if worker_exe.is_file() else None
    )
    print(f"WORKER SHA256: {worker_sha}", flush=True)

    report: dict = {"worker_sha256": worker_sha, "scenarios": {}}

    # 1. surface_extend ('same' and 'tangent')
    base_arc = [
        {
            "op": "sketch",
            "label": "s1",
            "plane": "XY",
            "entities": [
                {
                    "type": "arc",
                    "name": "a1",
                    "center": [0, 0],
                    "radius": 20,
                    "start_angle": 0,
                    "end_angle": 90,
                }
            ],
        },
        {
            "op": "extrude",
            "label": "qarc",
            "sketch": "s1",
            "mode": "surface",
            "depth_type": "blind",
            "depth": 30,
        },
    ]
    st_s, nr_s, _ = run_plan(
        "live122_ext_same",
        base_arc
        + [
            {
                "op": "surface_extend",
                "label": "ext_s",
                "quilt": {"kind": "quilt_feature", "label": "qarc"},
                "edge_near": [20, 0, 15],
                "distance": 10.0,
                "extend_type": "same",
            }
        ],
    )
    assert_reloaded("surface_extend_same", st_s, nr_s)
    es = op_by_label(nr_s, "ext_s")
    assert es["area_delta_mm2"] > 290.0 and es["bbox_after_mm"]["min"][1] < -9.0
    assert es["bbox_after_mm"]["max"][0] < 19.99, es["bbox_after_mm"]

    st_t, nr_t, _ = run_plan(
        "live122_ext_tan",
        base_arc
        + [
            {
                "op": "surface_extend",
                "label": "ext_t",
                "quilt": {"kind": "quilt_feature", "label": "qarc"},
                "edge_near": [20, 0, 15],
                "distance": 10.0,
                "extend_type": "tangent",
            }
        ],
    )
    assert_reloaded("surface_extend_tangent", st_t, nr_t)
    et = op_by_label(nr_t, "ext_t")
    assert abs(et["area_delta_mm2"] - 300.0) < 0.1, et["area_delta_mm2"]
    assert abs(et["bbox_after_mm"]["min"][1] - (-10.0)) < 0.05, et["bbox_after_mm"]
    assert abs(et["bbox_after_mm"]["max"][0] - 20.0) < 0.05, et["bbox_after_mm"]
    report["scenarios"]["surface_extend"] = {
        "same_area_after_mm2": es["area_after_mm2"],
        "same_area_delta_mm2": es["area_delta_mm2"],
        "tangent_area_after_mm2": et["area_after_mm2"],
        "tangent_area_delta_mm2": et["area_delta_mm2"],
        "saved_file_reloaded_and_verified": True,
    }
    print("PASS 1: surface_extend", report["scenarios"]["surface_extend"], flush=True)

    # 2. delete_body
    st_db, nr_db, insp_db = run_plan(
        "live122_del_body",
        [
            {
                "op": "sketch",
                "label": "s1",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r1", "min": [0, 0], "max": [20, 10]}],
            },
            {
                "op": "extrude",
                "label": "b1",
                "sketch": "s1",
                "mode": "add",
                "depth_type": "blind",
                "depth": 10,
            },
            {
                "op": "sketch",
                "label": "s2",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r2", "min": [30, 0], "max": [40, 10]}],
            },
            {
                "op": "extrude",
                "label": "b2",
                "sketch": "s2",
                "mode": "add",
                "depth_type": "blind",
                "depth": 10,
                "new_body": True,
            },
            {"op": "delete_body", "label": "del_b2", "body_label": "b2"},
        ],
    )
    assert_reloaded("delete_body", st_db, nr_db)
    db = op_by_label(nr_db, "del_b2")
    assert db["before_active_body_count"] == 2 and db["after_active_body_count"] == 1
    assert abs(insp_db["volume_mm3"] - 2000.0) < 1e-3, insp_db["volume_mm3"]
    report["scenarios"]["delete_body"] = {
        "before_bodies": db["before_active_body_count"],
        "after_bodies": db["after_active_body_count"],
        "volume_after_mm3": insp_db["volume_mm3"],
        "saved_file_reloaded_and_verified": True,
    }
    print("PASS 2: delete_body", report["scenarios"]["delete_body"], flush=True)

    # 3. delete_quilt
    st_dq, nr_dq, insp_dq = run_plan(
        "live122_del_quilt",
        [
            {
                "op": "sketch",
                "label": "s1",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r1", "min": [0, 0], "max": [20, 10]}],
            },
            {"op": "surface_fill", "label": "q1", "sketch": "s1"},
            {
                "op": "sketch",
                "label": "s2",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r2", "min": [30, 0], "max": [50, 15]}],
            },
            {"op": "surface_fill", "label": "q2", "sketch": "s2"},
            {
                "op": "delete_quilt",
                "label": "del_q2",
                "reference": {"kind": "quilt_feature", "label": "q2"},
            },
        ],
    )
    assert_reloaded("delete_quilt", st_dq, nr_dq)
    dq = op_by_label(nr_dq, "del_q2")
    assert dq["before_non_empty_quilt_count"] == 2 and dq["after_non_empty_quilt_count"] == 1
    assert dq["target_quilt_removed"] is True and dq["target_quilt_after_face_count"] == 0
    kept_areas = [q["area_mm2"] for q in insp_dq.get("quilts", []) if q.get("face_count", 0) > 0]
    assert len(kept_areas) == 1 and abs(kept_areas[0] - 200.0) < 1e-3, kept_areas
    report["scenarios"]["delete_quilt"] = {
        "before_non_empty": dq["before_non_empty_quilt_count"],
        "after_non_empty": dq["after_non_empty_quilt_count"],
        "remaining_area_mm2": kept_areas[0],
        "saved_file_reloaded_and_verified": True,
    }
    print("PASS 3: delete_quilt", report["scenarios"]["delete_quilt"], flush=True)

    # 4. surface_boundary_fill Fail-Closed gate
    from creo_mechdog.capabilities import require_available

    try:
        require_available([{"op": "surface_boundary_fill", "label": "bf"}])
        raise AssertionError("surface_boundary_fill should remain gated")
    except ValueError as exc:
        assert "ProFeatureElemtreeExtract returns -18" in str(exc) and "create_code=-2" in str(
            exc
        ), str(exc)
        report["scenarios"]["surface_boundary_fill_gate"] = {
            "gated": True,
            "reason_excerpt": str(exc)[:220],
        }
    print("PASS 4: surface_boundary_fill Fail-Closed gate", flush=True)

    # 5. extrude(mode='surface') with draft_angle=10.0, start_offset=5.0, and to_surface
    st_se, nr_se, insp_se = run_plan(
        "live122_se_draft",
        [
            {
                "op": "datum_plane",
                "label": "top_lim",
                "reference": {"kind": "datum_plane", "axis": "z", "offset": 0},
                "offset": 25.0,
            },
            {
                "op": "sketch",
                "label": "s_d",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r1", "min": [0, 0], "max": [20, 20]}],
            },
            {
                "op": "extrude",
                "label": "q_draft",
                "sketch": "s_d",
                "mode": "surface",
                "depth_type": "blind",
                "depth": 20.0,
                "draft_angle": 10.0,
            },
            {
                "op": "sketch",
                "label": "s_o",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "r2", "min": [40, 0], "max": [60, 20]}],
            },
            {
                "op": "extrude",
                "label": "q_off",
                "sketch": "s_o",
                "mode": "surface",
                "depth_type": "to_surface",
                "to_surface_ref": {"kind": "datum_feature", "label": "top_lim"},
                "start_offset": 5.0,
            },
        ],
    )
    assert_reloaded("extrude_surface_draft_tosurf", st_se, nr_se)
    qs = [q for q in insp_se.get("quilts", []) if q.get("face_count", 0) > 0]
    assert len(qs) == 2, qs
    # Untapered 4x20x20 = 1600 mm2; flared at 10 deg gives strictly larger area.
    assert max(q["area_mm2"] for q in qs) > 1650.0, qs
    report["scenarios"]["extrude_surface_draft_and_offset"] = {
        "quilt_areas_mm2": sorted(q["area_mm2"] for q in qs),
        "saved_file_reloaded_and_verified": True,
    }
    print(
        "PASS 5: extrude(mode='surface') draft + start_offset + to_surface",
        report["scenarios"]["extrude_surface_draft_and_offset"],
        flush=True,
    )

    # 6. CrossCAD C1 via creo_execute_ir: cascaded trim -> trim -> thicken
    ir_chain = {
        "schema_version": "crosscad-ir/1.2",
        "units": "meters",
        "nodes": [
            {
                "id": "sk1",
                "type": "sketch",
                "frame": {"origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 1, 0]},
                "profile": [
                    {"kind": "rectangle", "cx": 0.02, "cy": 0.015, "width": 0.04, "height": 0.03}
                ],
            },
            {"id": "q1", "type": "surface_planar", "sketch": "sk1"},
            {
                "id": "t1",
                "type": "trim_surface",
                "surface_bodies": ["q1"],
                "trim_tool": {"datum": "right", "offset": 0.03},
                "pick_points": [[0.01, 0.015, 0.0]],
                "keep": True,
                "mutual": False,
            },
            {
                "id": "t2",
                "type": "trim_surface",
                "surface_bodies": ["t1"],
                "trim_tool": {"datum": "top", "offset": 0.02},
                "pick_points": [[0.01, 0.01, 0.0]],
                "keep": True,
                "mutual": False,
            },
            {"id": "th1", "type": "thicken", "surface": "t2", "thickness": 0.002, "side": "side1"},
        ],
    }
    st_irc, nr_irc, insp_irc = run_ir("live122_ir_chain", ir_chain)
    assert_reloaded("crosscad_cascaded_trim_thicken", st_irc, nr_irc)
    assert abs(insp_irc["volume_mm3"] - 1200.0) < 1e-2, insp_irc["volume_mm3"]

    # CrossCAD C1 surface_cut + var_fillet
    ir_sc_vf = {
        "schema_version": "crosscad-ir/1.2",
        "units": "meters",
        "nodes": [
            {
                "id": "sk1",
                "type": "sketch",
                "frame": {"origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 1, 0]},
                "profile": [
                    {"kind": "rectangle", "cx": 0.02, "cy": 0.015, "width": 0.04, "height": 0.03}
                ],
            },
            {"id": "b1", "type": "extrude", "sketch": "sk1", "operation": "boss", "depth": 0.02},
            {
                "id": "sk2",
                "type": "sketch",
                "frame": {"origin": [0, 0, 0.01], "xdir": [1, 0, 0], "ydir": [0, 1, 0]},
                "profile": [
                    {"kind": "rectangle", "cx": 0.02, "cy": 0.015, "width": 0.06, "height": 0.05}
                ],
            },
            {"id": "q_cut", "type": "surface_planar", "sketch": "sk2"},
            {"id": "sc1", "type": "surface_cut", "surface": "q_cut", "flip_side": False},
            {
                "id": "vf1",
                "type": "var_fillet",
                "control_points": [
                    {"ratio": 0.0, "radius": 0.001},
                    {"ratio": 1.0, "radius": 0.003},
                ],
                "edges": [{"near": [0.04, 0.03, 0.005]}],
            },
        ],
    }
    st_sv, nr_sv, insp_sv = run_ir("live122_ir_sc_vf", ir_sc_vf)
    assert_reloaded("crosscad_surface_cut_var_fillet", st_sv, nr_sv)
    # 40x30x20=24000 cut at z=10 -> 12000 minus variable fillet
    assert 11500.0 < insp_sv["volume_mm3"] < 12000.0, insp_sv["volume_mm3"]
    report["scenarios"]["crosscad_c1_profile_120"] = {
        "cascaded_trim_thicken_volume_mm3": insp_irc["volume_mm3"],
        "surface_cut_var_fillet_volume_mm3": insp_sv["volume_mm3"],
        "saved_file_reloaded_and_verified": True,
    }
    print(
        "PASS 6: CrossCAD C1 Profile 1.2.0",
        report["scenarios"]["crosscad_c1_profile_120"],
        flush=True,
    )

    # 7. End-to-end compound freeform surface part:
    #    surface extrude (draft) -> surface_extend -> cascaded trim #1 & #2 -> thicken -> delete_quilt (helper)
    st_e2e, nr_e2e, insp_e2e = run_plan(
        "live122_e2e_compound",
        [
            {
                "op": "sketch",
                "label": "sk_main",
                "plane": "XY",
                "entities": [
                    {
                        "type": "arc",
                        "name": "a1",
                        "center": [0, 0],
                        "radius": 20,
                        "start_angle": 0,
                        "end_angle": 90,
                    }
                ],
            },
            {
                "op": "extrude",
                "label": "q_main",
                "sketch": "sk_main",
                "mode": "surface",
                "depth_type": "blind",
                "depth": 30.0,
                "draft_angle": 5.0,
            },
            {
                "op": "surface_extend",
                "label": "q_ext",
                "quilt": {"kind": "quilt_feature", "label": "q_main"},
                "edge_near": [14.14, 14.14, 30.0],
                "distance": 10.0,
                "extend_type": "same",
            },
            {
                "op": "datum_plane",
                "label": "pl_t1",
                "reference": {"kind": "datum_plane", "axis": "z", "offset": 0},
                "offset": 35.0,
            },
            {
                "op": "surface_trim",
                "label": "tr1",
                "target": {"kind": "quilt_feature", "label": "q_ext"},
                "tool": {"kind": "datum_plane", "label": "pl_t1"},
                "keep_near_point": [14.14, 14.14, 15.0],
            },
            {
                "op": "datum_plane",
                "label": "pl_t2",
                "reference": {"kind": "datum_plane", "axis": "z", "offset": 0},
                "offset": 5.0,
            },
            {
                "op": "surface_trim",
                "label": "tr2",
                "target": {"kind": "quilt_feature", "label": "tr1"},
                "tool": {"kind": "datum_plane", "label": "pl_t2"},
                "keep_near_point": [14.14, 14.14, 20.0],
            },
            {
                "op": "thicken",
                "label": "shell_body",
                "reference": {"kind": "quilt_feature", "label": "tr2"},
                "thickness": 2.0,
                "side": "positive",
                "mode": "add",
            },
            # Extra helper quilt cleaned up via delete_quilt
            {
                "op": "sketch",
                "label": "sk_help",
                "plane": "XY",
                "entities": [{"type": "rectangle", "name": "rh", "min": [50, 0], "max": [70, 15]}],
            },
            {"op": "surface_fill", "label": "q_help", "sketch": "sk_help"},
            {
                "op": "delete_quilt",
                "label": "del_help",
                "reference": {"kind": "quilt_feature", "label": "q_help"},
            },
        ],
    )
    assert_reloaded("e2e_compound_freeform", st_e2e, nr_e2e)
    dh = op_by_label(nr_e2e, "del_help")
    assert dh["target_quilt_removed"] is True
    assert insp_e2e["volume_mm3"] > 1000.0
    report["scenarios"]["e2e_compound_freeform"] = {
        "final_volume_mm3": insp_e2e["volume_mm3"],
        "helper_quilt_removed": dh["target_quilt_removed"],
        "after_non_empty_quilts": dh["after_non_empty_quilt_count"],
        "saved_file_reloaded_and_verified": True,
    }
    print("PASS 7: e2e compound freeform", report["scenarios"]["e2e_compound_freeform"], flush=True)

    report["elapsed_s"] = round(time.time() - t0, 2)
    out = ROOT / "build" / "live_test_v0122_surface_tier1.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nALL 7/7 SCENARIOS PASSED in {report['elapsed_s']}s -> {out}", flush=True)


if __name__ == "__main__":
    main()

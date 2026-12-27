"""Creo live acceptance for FEAT-260, FEAT-261, BUG-373/374 routes and BUG-376 (0.122.0 branch).

Scenarios:
1. FEAT-260: glasses open-chain surface_sweep subgraph via creo_execute_ir (C1, 1.2).
2. FEAT-261: mirror_body constrained C1 lowering (feature replay merge/no-merge,
   sole-active-body whole-part merge mirror) via creo_execute_ir.
3. BUG-373 native route + BUG-376 receipt: freeform sweep quilt trimmed by a sketch
   tool (auto-curtain FEAT-241) and keep_near_point; checks additive receipt fields
   and compact projection fields, plus BUG-374 pre-submission refusal offline.

Every mutating scenario asserts saved_file_reloaded_and_verified=True.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from creo_mechdog import bridge, generic_bridge, server
from creo_mechdog.crosscad import CrossCADCompilationError, compile_sw_graph


def wait_ready(timeout: float = 120.0) -> dict:
    async def _poll() -> dict:
        deadline = time.time() + timeout
        first = True
        while time.time() < deadline:
            res = await server.creo_startup_status(retry=first)
            first = False
            if res.get("state") == "ready":
                return res
            if res.get("state") in ("failed", "error") and not res.get("coordinator_running"):
                raise RuntimeError(f"Startup failed: {res}")
            await asyncio.sleep(2.0)
        raise TimeoutError("Timed out waiting for Creo startup ready")

    return asyncio.run(_poll())


def run_plan(model_name: str, operations: list[dict]) -> tuple[dict, dict, dict]:
    accepted = generic_bridge.submit(
        operations=operations,
        model_name=model_name,
        verify_mode="final_reload",
        replace_if_exists=False,
    )
    jid = accepted["job_id"]
    deadline = time.time() + 240.0
    while time.time() < deadline:
        st = bridge.get_job(jid)
        if st.get("status") in ("succeeded", "failed", "unknown"):
            nr_p = bridge.job_path(jid) / "native_result.json"
            nr = json.loads(nr_p.read_text(encoding="utf-8")) if nr_p.is_file() else {}
            return st, nr, (nr.get("inspection") or {})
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
                replace_if_exists=False,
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
        deadline = time.time() + 240.0
        while time.time() < deadline:
            st = bridge.get_job(jid)
            if st.get("status") in ("succeeded", "failed", "unknown"):
                nr_p = bridge.job_path(jid) / "native_result.json"
                nr = json.loads(nr_p.read_text(encoding="utf-8")) if nr_p.is_file() else {}
                return st, nr, (nr.get("inspection") or {})
            time.sleep(0.5)
        raise TimeoutError(f"IR job {jid} timed out")
    finally:
        Path(ir_path).unlink(missing_ok=True)


def op_by_label(nr: dict, label: str) -> dict:
    for op in nr.get("operations", []):
        if op.get("label") == label:
            return op
    raise KeyError(f"Operation label {label!r} not found")


def assert_reloaded(label: str, st: dict, nr: dict) -> None:
    if st.get("status") != "succeeded":
        raise AssertionError(f"[{label}] failed: {st.get('message')} errors={st.get('errors')}")
    if nr.get("saved_file_reloaded_and_verified") is not True:
        raise AssertionError(f"[{label}] saved_file_reloaded_and_verified != True")


def _sketch_rect(ox_mm: float = 5.0) -> dict:
    return {
        "id": "s1",
        "type": "sketch",
        "ref": {"datum": "top"},
        "frame": {
            "origin": [ox_mm / 1000.0, 0.0, 0.0],
            "xdir": [1.0, 0.0, 0.0],
            "ydir": [0.0, 0.0, -1.0],
        },
        "profile": [
            {"kind": "line", "x1": -0.01, "y1": -0.01, "x2": 0.01, "y2": -0.01},
            {"kind": "line", "x1": 0.01, "y1": -0.01, "x2": 0.01, "y2": 0.01},
            {"kind": "line", "x1": 0.01, "y1": 0.01, "x2": -0.01, "y2": 0.01},
            {"kind": "line", "x1": -0.01, "y1": 0.01, "x2": -0.01, "y2": -0.01},
        ],
    }


def main() -> None:
    t0 = time.time()
    wait_ready()
    stamp = int(time.time()) % 100000000
    report: dict = {"stamp": stamp, "scenarios": {}}

    # Offline glasses full graph: GAPs drop from 6 to 4 with accurate BUG-373 texts.
    glasses_path = ROOT / "tmp_plans" / "sg_ir_p11_test.json"
    if glasses_path.is_file():
        g_full = json.loads(glasses_path.read_text(encoding="utf-8"))
        g_full = dict(
            g_full,
            schema_version="crosscad-ir/1.2",
            profile_version="1.2.0",
            extrude_direction_basis="sketch_frame",
        )
        try:
            compile_sw_graph(g_full)
            raise AssertionError("Expected 4 remaining GAPs on glasses full graph")
        except CrossCADCompilationError as exc:
            codes = [(x["node_id"], x["code"], x["message"]) for x in exc.gaps]
            trim_gaps = [x for x in codes if x[1] and x[0] in ("frame_outer_trim", "lens_trim")]
            assert len(codes) == 4, codes
            assert all("Source sheet is not unique" not in m for _, _, m in trim_gaps), trim_gaps
            report["glasses_full_ir_gaps"] = [m[:140] for _, _, m in codes]

    # 1. FEAT-260 surface_sweep open-chain
    g_t1 = {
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
                    "origin": [0.0, 0.0, 0.017335],
                    "xdir": [1.0, 0.0, 0.0],
                    "ydir": [0.0, 0.0, 1.0],
                },
                "profile": [
                    {
                        "kind": "arc",
                        "cx": 0.0,
                        "cy": -0.132665,
                        "x1": 0.0,
                        "y1": -0.017335,
                        "x2": 0.048266,
                        "y2": -0.009358,
                        "dir": 1,
                    },
                    {
                        "kind": "arc",
                        "cx": 0.037004,
                        "cy": -0.023781,
                        "x1": 0.048266,
                        "y1": -0.009358,
                        "x2": 0.071974,
                        "y2": 0.022331,
                        "dir": 1,
                    },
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
                        "cx": 0.05327806354,
                        "cy": -0.01365326475,
                        "x1": 0.05327806354,
                        "y1": -0.06865293468,
                        "x2": 0.05327806354,
                        "y2": 0.04134640518,
                        "dir": 1,
                    }
                ],
            },
            {
                "id": "visor_frame_surf",
                "type": "surface_sweep",
                "sketch": "sk_prof",
                "path": "sk_path",
            },
        ],
    }
    # Prefer exact glasses subgraph nodes when local fixture exists.
    if glasses_path.is_file():
        gd = json.loads(glasses_path.read_text(encoding="utf-8"))
        keep = ("sk_visor_path", "sk_visor_prof", "visor_frame_surf")
        g_t1 = dict(
            gd,
            schema_version="crosscad-ir/1.2",
            profile_version="1.2.0",
            extrude_direction_basis="sketch_frame",
            nodes=[n for n in gd["nodes"] if n["id"] in keep],
        )
    st, nr, insp = run_ir(f"t1_sw_{stamp}", g_t1)
    assert_reloaded("t1_surface_sweep", st, nr)
    sg = op_by_label(nr, "visor_frame_surf").get("sweep_geometry") or {}
    assert sg.get("trajectory_start_verified") is True, sg
    assert (sg.get("profile_frame_alignment") or {}).get("applied") is True, sg
    quilts = insp.get("quilts") or []
    area = quilts[0].get("area_mm2") if quilts else None
    assert area and abs(area - 5350.650692637) < 0.01, area
    report["scenarios"]["t1_surface_sweep"] = {
        "job_id": st.get("job_id"),
        "area_mm2": area,
        "trajectory_start_verified": sg.get("trajectory_start_verified"),
    }
    print("PASS t1_surface_sweep area=", area, flush=True)

    # 2. FEAT-261 mirror_body (three safe subsets)
    g_a = {
        "schema_version": "crosscad-ir/1.2",
        "profile_version": "1.2.0",
        "extrude_direction_basis": "sketch_frame",
        "units": "meters",
        "nodes": [
            _sketch_rect(5.0),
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
        ],
    }
    st, nr, insp = run_ir(f"t2a_{stamp}", g_a)
    assert_reloaded("t2_merge_true_replay", st, nr)
    va = insp.get("volume_mm3")
    assert va and abs(va - 12000.0) < 60.0, va
    report["scenarios"]["t2_merge_true_replay"] = {"job_id": st.get("job_id"), "volume_mm3": va}

    g_b = json.loads(json.dumps(g_a))
    g_b["nodes"][1]["merge_result"] = False
    g_b["nodes"][2]["merge_solids"] = False
    st, nr, insp = run_ir(f"t2b_{stamp}", g_b)
    assert_reloaded("t2_merge_false_replay", st, nr)
    vb = insp.get("volume_mm3")
    bodies_b = [b for b in (insp.get("bodies") or []) if b.get("state_name") == "active"]
    assert vb and abs(vb - 16000.0) < 80.0, vb
    assert len(bodies_b) == 2, bodies_b
    report["scenarios"]["t2_merge_false_replay"] = {
        "job_id": st.get("job_id"),
        "volume_mm3": vb,
        "active_bodies": len(bodies_b),
    }

    sk_c = _sketch_rect(0.0)
    sk_c["profile"] = [
        {"kind": "line", "x1": -0.015, "y1": -0.01, "x2": 0.015, "y2": -0.01},
        {"kind": "line", "x1": 0.015, "y1": -0.01, "x2": 0.015, "y2": 0.01},
        {"kind": "line", "x1": 0.015, "y1": 0.01, "x2": -0.015, "y2": 0.01},
        {"kind": "line", "x1": -0.015, "y1": 0.01, "x2": -0.015, "y2": -0.01},
    ]
    g_c = {
        "schema_version": "crosscad-ir/1.2",
        "profile_version": "1.2.0",
        "extrude_direction_basis": "sketch_frame",
        "units": "meters",
        "nodes": [
            sk_c,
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
        ],
    }
    st, nr, insp = run_ir(f"t2c_{stamp}", g_c)
    assert_reloaded("t2_whole_part_merge", st, nr)
    vc = insp.get("volume_mm3")
    # side='both' thickness=0.002 -> 2T = 4mm native wall: 30*20*4 = 2400 mm3; symmetric merge stays 2400.
    assert vc and abs(vc - 2400.0) < 20.0, vc
    assert abs((insp.get("total_surface_area_mm2") or 0) - 1600.0) < 10.0, insp.get(
        "total_surface_area_mm2"
    )
    report["scenarios"]["t2_whole_part_merge"] = {
        "job_id": st.get("job_id"),
        "volume_mm3": vc,
        "surface_area_mm2": insp.get("total_surface_area_mm2"),
    }
    print("PASS mirror_body three subsets", flush=True)

    # 3. BUG-373 native route (sketch tool auto-curtain) + BUG-376 additive receipt fields.
    trim_ops = [
        {
            "op": "sketch",
            "label": "sk_path",
            "plane": "XY",
            "entities": [{"type": "line", "name": "e1", "start": [0, 0], "end": [80, 0]}],
        },
        {
            "op": "sketch",
            "label": "sk_prof",
            "plane": {
                "origin": [0, 0, 0],
                "u_axis": [0, 1, 0],
                "v_axis": [0, 0, 1],
            },
            "entities": [
                {
                    "type": "arc",
                    "name": "p1",
                    "center": [0, -60],
                    "radius": 60,
                    "start_angle": -50,
                    "end_angle": 50,
                    "dir": 1,
                }
            ],
        },
        {
            "op": "sweep",
            "label": "sw_surf",
            "mode": "surface",
            "trajectory": "sk_path",
            "profile": [
                {
                    "type": "arc",
                    "name": "p1",
                    "center": [0, -60],
                    "radius": 60,
                    "start_angle": -50,
                    "end_angle": 50,
                    "dir": 1,
                }
            ],
            "profile_frame": {"u_axis": [0, 1, 0], "v_axis": [0, 0, 1]},
            "trajectory_start": "start",
        },
        {
            "op": "sketch",
            "label": "sk_cut",
            "plane": "XZ",
            "entities": [
                {"type": "line", "name": "e1", "start": [40, -150], "end": [40, 150]},
            ],
        },
        {
            "op": "surface_trim",
            "label": "sw_trim",
            "target": {"kind": "quilt_feature", "label": "sw_surf"},
            "tool": {"kind": "sketch", "label": "sk_cut"},
            "keep_near_point": [20.0, 60.0, -60.0],
        },
    ]
    # BUG-374: same-plan quilt_feature mirror of trim label refused pre-submission.
    refused = False
    try:
        generic_bridge.submit(
            operations=trim_ops
            + [
                {
                    "op": "mirror",
                    "label": "bad_m",
                    "plane": "YZ",
                    "references": [{"kind": "quilt_feature", "label": "sw_trim"}],
                }
            ],
            model_name=f"t4_refused_{stamp}",
            verify_mode="final_reload",
            replace_if_exists=False,
        )
    except ValueError as exc:
        refused = "kept_quilt_id" in str(exc) and "surface_trim" in str(exc)
    assert refused, "BUG-374 same-plan surface_trim quilt_feature mirror was not refused"
    report["scenarios"]["t4_preflight_refused"] = True

    st_t, nr_t, _ = run_plan(f"trim_t6_{stamp}", trim_ops)
    assert_reloaded("native_sketch_tool_trim", st_t, nr_t)
    tr = op_by_label(nr_t, "sw_trim")
    assert tr.get("kept_quilt_id") is not None, tr
    assert tr.get("kept_quilt_visit_code") == -4, tr.get("kept_quilt_visit_code")
    assert tr.get("kept_quilt_visit_code_name") == "PRO_TK_E_NOT_FOUND", tr
    note = tr.get("kept_quilt_source_note") or ""
    assert "Expected fallback" in note and "PRO_TK_E_NOT_FOUND" in note, note
    assert (tr.get("result_quilt_handle") or {}).get("available") is True

    compact_job = bridge.get_job(st_t.get("job_id"), detail="compact")
    compact_ops = (
        compact_job.get("operations") or (compact_job.get("result") or {}).get("operations") or []
    )
    c_tr = next((o for o in compact_ops if o.get("label") == "sw_trim"), None)
    if c_tr is not None and ("kept_quilt_source" in c_tr):
        assert "kept_quilt_visit_code_name" in c_tr, c_tr
        assert "kept_quilt_source_note" in c_tr, c_tr

    report["scenarios"]["trim_route_and_t6"] = {
        "job_id": st_t.get("job_id"),
        "kept_quilt_id": tr.get("kept_quilt_id"),
        "kept_quilt_visit_code_name": tr.get("kept_quilt_visit_code_name"),
        "area_after_mm2": tr.get("area_after_mm2"),
    }
    print(
        "PASS trim route + BUG-376 receipt fields",
        json.dumps(report["scenarios"]["trim_route_and_t6"]),
        flush=True,
    )

    report["elapsed_s"] = round(time.time() - t0, 1)
    out = ROOT / "build" / "feedback_quickwins_live_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL LIVE SCENARIOS PASSED ->", out, flush=True)


if __name__ == "__main__":
    main()

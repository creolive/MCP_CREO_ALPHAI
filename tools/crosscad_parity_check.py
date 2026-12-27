"""CR-02 parity gate: compare ``crosscad_ir.validate()`` against Creo ``validate_profile()``.

Run offline (zero Creo calls)::

    python tools/crosscad_parity_check.py
    python tools/crosscad_parity_check.py --conformance-dir build/crosscad-ir-v1.1.2

Exit 0 when every fixture and built-in corpus sample agrees on Layer 1 validity
(modulo documented Creo Layer 2 GAPs) with zero unexplained discrepancies.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import crosscad_ir

try:
    from creo_mechdog.crosscad.profile import (
        _select_crosscad_ir_profile,
        crosscad_ir_contract_version,
        validate_profile,
    )
except ModuleNotFoundError:  # unpacked source tree without editable install
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from creo_mechdog.crosscad.profile import (
        _select_crosscad_ir_profile,
        crosscad_ir_contract_version,
        validate_profile,
    )


#: Built-in offline corpus ensuring parity checks work even without an external fixtures checkout.
_BUILTIN_CORPUS: list[dict[str, Any]] = [
    {
        "id": "builtin_valid_extrude",
        "expect_valid": True,
        "graph": {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                },
            ],
        },
    },
    {
        "id": "builtin_valid_sweep_nonadjacent",
        "expect_valid": True,
        "graph": {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk_prof",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "circle", "diameter": 0.01}],
                },
                {
                    "id": "sk_path",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 0.0, 1.0],
                    },
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.05, "y2": 0.0}],
                },
                {"id": "sw1", "type": "sweep", "sketch": "sk_prof", "path": "sk_path"},
            ],
        },
    },
    {
        "id": "builtin_invalid_units",
        "expect_valid": False,
        "graph": {
            "schema_version": "crosscad-ir/1.0",
            "units": "mm",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "circle", "diameter": 0.02}],
                }
            ],
        },
    },
    {
        "id": "builtin_invalid_topology_index",
        "expect_valid": False,
        "graph": {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                    "edge_indices": [0],
                },
            ],
        },
    },
    {
        "id": "builtin_invalid_helix_nonadjacent",
        "expect_valid": False,
        "graph": {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "circle", "diameter": 0.02}],
                },
                {
                    "id": "sk2",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "circle", "diameter": 0.01}],
                },
                {
                    "id": "hx1",
                    "type": "helix",
                    "sketch": "sk1",
                    "pitch": 0.005,
                    "revolutions": 3.0,
                },
            ],
        },
    },
    {
        "id": "builtin_valid_v12_creo_ext",
        "expect_valid": True,
        "graph": {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "extensions_used": ["creo"],
            "extensions": {"creo": {"note": "parity"}},
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                },
            ],
        },
    },
    {
        "id": "builtin_valid_v12_foreign_used_ext",
        "expect_valid": True,
        "graph": {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "extensions_used": ["catia"],
            "extensions_required": [],
            "extensions": {"catia": {"part_body": "PartBody"}},
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                },
            ],
        },
    },
    {
        "id": "builtin_invalid_v12_missing_direction_basis",
        "expect_valid": False,
        "graph": {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                },
            ],
        },
    },
    {
        "id": "builtin_invalid_v12_undeclared_ext",
        "expect_valid": False,
        "graph": {
            "schema_version": "crosscad-ir/1.2",
            "extrude_direction_basis": "sketch_frame",
            "units": "meters",
            "extensions": {"solidworks": {"config": "Default"}},
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {
                        "origin": [0.0, 0.0, 0.0],
                        "xdir": [1.0, 0.0, 0.0],
                        "ydir": [0.0, 1.0, 0.0],
                    },
                    "profile": [{"kind": "rectangle", "width": 0.05, "height": 0.03}],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "depth": 0.02,
                },
            ],
        },
    },
]


def _evaluate_sample(
    sample_id: str,
    graph: dict[str, Any],
    *,
    profile: str | None = None,
    expect_valid: bool | None = None,
) -> dict[str, Any]:
    sv = graph.get("schema_version") if isinstance(graph.get("schema_version"), str) else None
    pv = graph.get("profile_version") if isinstance(graph.get("profile_version"), str) else ""
    cx_profile = profile or _select_crosscad_ir_profile(sv, pv)
    cx_rep = crosscad_ir.validate(graph, profile=cx_profile)
    creo_rep = validate_profile(graph, infer_missing_datum_frames=False)

    cx_ok = len(cx_rep.errors) == 0
    creo_l1_errors = [
        e for e in creo_rep.errors if e.get("code") != "EXTENSION_REQUIRED_UNSUPPORTED"
    ]
    creo_l1_ok = len(creo_l1_errors) == 0
    creo_rejected = not creo_rep.ok
    discrepancies: list[str] = []
    if cx_ok and not creo_l1_ok:
        discrepancies.append(
            f"False reject: crosscad_ir valid but creo.errors={[e['code'] for e in creo_l1_errors]}"
        )
    elif (not cx_ok) and (not creo_rejected):
        discrepancies.append(
            f"False accept: crosscad_ir.errors={[e.get('code') for e in cx_rep.errors]} "
            "but creo accepted with zero errors and zero gaps"
        )
    if expect_valid is not None and cx_ok != expect_valid:
        discrepancies.append(
            f"Expected valid={expect_valid}, got crosscad_ir_ok={cx_ok} "
            f"(errors={[e.get('code') for e in cx_rep.errors]})"
        )
    return {
        "id": sample_id,
        "crosscad_ir_ok": cx_ok,
        "creo_l1_ok": creo_l1_ok,
        "creo_gap_codes": [g["code"] for g in creo_rep.gaps],
        "crosscad_ir_error_codes": [e.get("code") for e in cx_rep.errors],
        "creo_error_codes": [e["code"] for e in creo_rep.errors],
        "ok": not discrepancies,
        "discrepancies": discrepancies,
    }


def run_parity_check(conformance_dir: Path | None = None) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for item in _BUILTIN_CORPUS:
        results.append(
            _evaluate_sample(
                item["id"],
                item["graph"],
                expect_valid=item["expect_valid"],
            )
        )

    conformance_checked = 0
    if conformance_dir is not None:
        manifest_path = conformance_dir / "conformance" / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Conformance manifest not found: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for item in manifest.get("fixtures", []):
            fpath = conformance_dir / item["path"]
            graph = json.loads(fpath.read_text(encoding="utf-8-sig"))
            l0_expect = str(item.get("expect", {}).get("L0", ""))
            expect_valid = (
                True
                if l0_expect == "valid"
                else (False if l0_expect.startswith("invalid:") else None)
            )
            results.append(
                _evaluate_sample(
                    f"conformance:{item['id']}",
                    graph,
                    profile=item.get("profile"),
                    expect_valid=expect_valid,
                )
            )
            conformance_checked += 1

    failures = [r for r in results if not r["ok"]]
    return {
        "crosscad_ir_version": crosscad_ir_contract_version(),
        "builtin_checked": len(_BUILTIN_CORPUS),
        "conformance_checked": conformance_checked,
        "total_checked": len(results),
        "discrepancy_count": len(failures),
        "ok": len(failures) == 0,
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--conformance-dir",
        type=Path,
        default=None,
        help="Optional path to a CrossCAD-IR checkout containing conformance/manifest.json",
    )
    args = parser.parse_args(argv)
    report = run_parity_check(args.conformance_dir.resolve() if args.conformance_dir else None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

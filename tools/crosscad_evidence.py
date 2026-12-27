"""Create verified crosscad-evidence/1 records from Creo jobs or a serial live run."""

import argparse
import asyncio
import hashlib
import json
import math
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import crosscad_ir
from crosscad_ir.baseline import compare
from crosscad_ir.evidence import sha256_file, verify_file

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from creo_mechdog.crosscad.baseline import extract_creo_measurement
from version import VERSION

# Analytic solutions are specific to these exact LF-normalized fixtures.
FIXTURES = {
    "19f62df3a13b5a3e2b2bcd8f105cf226c6bf440e7402e0c9308ab1ff745be339": "dual",
    "9b04bf5643eaccd47f55d473082469add03398a155a41ae980da4561e459448d": "F1",
    "6c563a31957c349ac65cdfb6236b0616c364e225c1691fb20030c44855186474": "F2",
    "447327d3c09c8ef62f8f823cb0f5fcb4b9ba37e848ac0f344653f3dc6e38d325": "F3",
    "0f09ce52a1fd91b5dcea6ce70062202caad574a3c113f17b322f66bd0de53181": "F4",
    "3ea726265d5ef031e2d25da4c1c52da8cc202f039cff5da237cea724fbb1f031": "F5",
    "45afde55e8e0bcc405055f16363cee4995cffa3038d1d0296c2c1c9d54614f93": "F6",
    "c93229d30cc4d347b432ed9fd4c5dece17992a1b88f01adf2dc8dd3ec3451b63": "N1",
    "5f9968275b1df2939fc5870736306ee402c1b9aa0ccdba38f2a4d4db9d0ce668": "N2",
    "960ca1b5454ef19b4f8e77227dae5bc66c1724bf4d0d84a7ca5a8cf7629e50d0": "N3",
    "ca79a2f910c5fa5f7371a322f96e6ea681243ceec95652527588831a0adddf0c": "N4",
    "0d5144147336695ec01d667daba06ad6010a52f8849a7643a0c9b1ec3baccded": "surface_cut_var_fillet",
}


def evidence_source(digest, source_cad=None):
    """IR source_cad selects modeling conventions, not proof of an export."""
    if source_cad == "hand_authored":
        return source_cad
    if source_cad is not None:
        raise ValueError("Only hand_authored may override reviewed provenance")
    # CrossCAD-IR PR #7 confirmed these exact two SolidWorks inputs.
    if FIXTURES.get(digest) in ("F3", "F6"):
        return "solidworks"
    return "hand_authored"


def tensor(xx, yy, zz, xy=0.0, xz=0.0, yz=0.0):
    return dict(Ixx=xx, Iyy=yy, Izz=zz, Ixy=xy, Ixz=xz, Iyz=yz, inertia_product_sign="physics")


def analytic_baseline(digest):
    """Integrate prisms in mm with uniform reference density 1 g/cm³."""
    case = FIXTURES.get(digest)
    if not case:
        raise ValueError("Unknown fixture content: supply --baseline in SI units")
    # Each tuple holds signed volume, centroid, and central integrals x²,y²,z²,xy per volume.
    parts = []

    def box(w, h, d, x, y, z, sign=1):
        parts.append((sign * w * h * d, x, y, z, w * w / 12, h * h / 12, d * d / 12, 0))

    if case in ("F1", "F2", "F3", "F4"):
        z = -10 if case == "F1" else 10
        box(60, 40, 20, 10, 0, z)
        lo, hi = [-20, -20, z - 10], [40, 20, z + 10]
        area = 8800
    elif case in ("N1", "N2", "N3", "N4"):
        cy = -5 if case == "N4" else 5
        cz = 10 if case == "N2" else -10
        box(60, 40, 20, 10, cy, cz)
        lo, hi = [-20, cy - 20, cz - 10], [40, cy + 20, cz + 10]
        area = 8800
    elif case == "surface_cut_var_fillet":
        # 80x60x15 box minus linear-variation fillet r(z)=1+z/15 along (40,30,z).
        box(80, 60, 15, 0, 0, 7.5)
        pi = math.pi
        offset = 4 / pi
        n = 300
        hz = 15.0 / n
        sv = sx = sy = sz = sxx = syy = szz = sxy = sxz = syz = 0.0
        for i in range(n + 1):
            w = hz / 3.0 * (1 if i in (0, n) else (4 if i % 2 else 2))
            z = i * hz
            r = 1.0 + z / 15.0
            r2 = r * r
            var_q = (9.0 / 4.0 - offset**2) * (r / 3.0) ** 2
            cov_q = (9.0 / (2.0 * pi) - offset**2) * (r / 3.0) ** 2
            # Subtract r x r corner square at (40 - r/2, 30 - r/2), add quarter disk.
            for a_z, cx, cy, vx, vy, cov in (
                (-r2, 40.0 - r / 2.0, 30.0 - r / 2.0, r2 / 12.0, r2 / 12.0, 0.0),
                (
                    pi * r2 / 4.0,
                    40.0 - r + r * offset / 3.0,
                    30.0 - r + r * offset / 3.0,
                    var_q,
                    var_q,
                    cov_q,
                ),
            ):
                dv = w * a_z
                sv += dv
                sx += dv * cx
                sy += dv * cy
                sz += dv * z
                sxx += dv * (vx + cx * cx)
                syy += dv * (vy + cy * cy)
                szz += dv * (z * z)
                sxy += dv * (cov + cx * cy)
                sxz += dv * (cx * z)
                syz += dv * (cy * z)
        v_box, cx_b, cy_b, cz_b, vx_b, vy_b, vz_b, _ = parts[0]
        volume = v_box + sv
        cg = [
            (v_box * cx_b + sx) / volume,
            (v_box * cy_b + sy) / volume,
            (v_box * cz_b + sz) / volume,
        ]
        xx = v_box * (vx_b + cx_b * cx_b) + sxx - volume * cg[0] * cg[0]
        yy = v_box * (vy_b + cy_b * cy_b) + syy - volume * cg[1] * cg[1]
        zz = v_box * (vz_b + cz_b * cz_b) + szz - volume * cg[2] * cg[2]
        xy = v_box * (cx_b * cy_b) + sxy - volume * cg[0] * cg[1]
        xz = v_box * (cx_b * cz_b) + sxz - volume * cg[0] * cg[2]
        yz = v_box * (cy_b * cz_b) + syz - volume * cg[1] * cg[2]
        area = (
            2 * 4800
            + 15 * 280
            - (1.0 - pi / 4.0) * (1.0**2 + 2.0**2)
            - 2.0 * 15.0 * 1.5
            + (pi / 2.0) * 15.0 * 1.5 * math.hypot(1.0, 1.0 / 15.0)
        )
        lo, hi = [-40, -30, 0], [40, 30, 15]
        return dict(
            volume_m3=volume * 1e-9,
            surface_area_m2=area * 1e-6,
            tight_bbox_m={"min": [x / 1000 for x in lo], "max": [x / 1000 for x in hi]},
            center_of_mass_m=[x / 1000 for x in cg],
            inertia_com_kg_m2=tensor(
                (yy + zz) * 1e-12,
                (xx + zz) * 1e-12,
                (xx + yy) * 1e-12,
                -xy * 1e-12,
                -xz * 1e-12,
                -yz * 1e-12,
            ),
        )
    elif case in ("F5", "F6"):
        # ADR-003: F6's reversed pad lies entirely inside the base.
        box(80, 60, 20, 0, 0, 0)
        lo, hi = [-40, -30, -10], [40, 30, 10]
        area = 15200
        if case == "F5":
            box(20, 20, 15, 0, 0, -17.5)
            lo[2] = -25
            area += 4 * 20 * 15
    else:
        box(80, 60, 20, 0, 0, 10)
        # Remove a through cylinder and replace one 3x3 corner by a quarter disk.
        pi = math.pi
        parts.append((-pi * 25 * 20, 20, 0, 10, 25 / 4, 25 / 4, 400 / 12, 0))
        box(3, 3, 20, 38.5, 28.5, 10, -1)
        offset = 4 / pi
        variance = 9 / 4 - offset**2
        parts.append(
            (
                pi * 9 * 5,
                37 + offset,
                27 + offset,
                10,
                variance,
                variance,
                400 / 12,
                9 / (2 * pi) - offset**2,
            )
        )
        area = 2 * (4800 - pi * 25 - 9 + pi * 9 / 4) + 20 * (280 + 10 * pi - 6 + 1.5 * pi)
        lo, hi = [-40, -30, 0], [40, 30, 20]
    volume = sum(p[0] for p in parts)
    cg = [sum(p[0] * p[i] for p in parts) / volume for i in (1, 2, 3)]
    xx = yy = zz = xy = 0.0
    for v, x, y, z, vx, vy, vz, cov in parts:
        xx += v * (vx + (x - cg[0]) ** 2)
        yy += v * (vy + (y - cg[1]) ** 2)
        zz += v * (vz + (z - cg[2]) ** 2)
        xy += v * (cov + (x - cg[0]) * (y - cg[1]))
    return dict(
        volume_m3=volume * 1e-9,
        surface_area_m2=area * 1e-6,
        tight_bbox_m={"min": [x / 1000 for x in lo], "max": [x / 1000 for x in hi]},
        center_of_mass_m=[x / 1000 for x in cg],
        inertia_com_kg_m2=tensor(
            (yy + zz) * 1e-12, (xx + zz) * 1e-12, (xx + yy) * 1e-12, -xy * 1e-12
        ),
    )


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def measure(receipt, mass_properties=None, inspection=None):
    result = receipt.get("result", receipt)
    for block in (receipt, result):
        if (
            block.get("status", "succeeded") != "succeeded"
            or block.get("success", True) is not True
        ):
            raise ValueError("Expected a successful terminal job")
        if (
            block.get("verify_mode", "final_reload") != "final_reload"
            or block.get("saved_file_reloaded_and_verified", True) is not True
        ):
            raise ValueError("Unverified job or unsafe verify_mode")
    if (
        result.get("verify_mode", receipt.get("verify_mode")) != "final_reload"
        or result.get(
            "saved_file_reloaded_and_verified", receipt.get("saved_file_reloaded_and_verified")
        )
        is not True
    ):
        raise ValueError("Explicit final_reload and verified save required")
    mp = mass_properties or result.get("mass_properties", {})
    insp = inspection or result.get("inspection") or result.get("inspection_summary", {})
    for source in (mp, insp):
        for key in ("model_id", "revision"):
            if key in source and key in receipt and source[key] != receipt[key]:
                raise ValueError(f"Mismatched {key}")
    m = extract_creo_measurement(mp, insp)
    actual = dict(
        volume_m3=m.volume_m3,
        surface_area_m2=m.surface_area_m2,
        center_of_mass_m=m.cg_m,
        tight_bbox_m={"min": m.bbox_min_m, "max": m.bbox_max_m},
        bbox_is_conservative=insp.get("bbox_is_conservative", False)
        or "conservative" in (m.bbox_basis or ""),
    )
    if m.inertia_tensor_m5 and m.density_kg_m3:
        t = m.inertia_tensor_m5
        actual["inertia_com_kg_m2"] = tensor(
            *(
                t[i][j] * m.density_kg_m3
                for i, j in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))
            )
        )
    return actual


def generate(
    fixture,
    receipt,
    output,
    *,
    repo_root,
    cad_version,
    operator,
    baseline=None,
    mass_properties=None,
    inspection=None,
    approximated=False,
    source_cad=None,
):
    fixture = fixture.resolve()
    digest = sha256_file(fixture)
    # MCP receipts hash the original bytes, evidence hashes canonical LF text.
    recorded = (receipt.get("ir_file") or {}).get("sha256")
    if recorded and recorded not in (digest, hashlib.sha256(fixture.read_bytes()).hexdigest()):
        raise ValueError("Receipt fixture SHA256 mismatch")
    expected = read(baseline) if baseline else analytic_baseline(digest)
    actual = measure(receipt, mass_properties, inspection)
    comparison = compare(expected, actual, approximated=approximated)
    warnings = []
    for block in (receipt, receipt.get("result", {})):
        for w in block.get("warnings", []):
            warnings.append(str(w.get("code", w) if isinstance(w, dict) else w))
    record = dict(
        evidence_schema="crosscad-evidence/1",
        fixture=fixture.relative_to(repo_root.resolve()).as_posix(),
        fixture_sha256=digest,
        link=dict(source_cad=evidence_source(digest, source_cad), target_cad="creo"),
        target=dict(
            cad_version=cad_version,
            server=f"MCP_CREO_MechDog {VERSION}",
            crosscad_ir_package=crosscad_ir.__version__,
        ),
        level="L3",
        verify_mode="final_reload",
        transfer_tier="feature",
        result=comparison["verdict"],
        metrics=comparison["metrics"],
        gaps=comparison["failures"] + comparison["unknowns"],
        baseline_sha256=sha256_file(baseline) if baseline else None,
        warnings=list(dict.fromkeys(warnings)),
        run_at=receipt.get("finished_at") or datetime.now(timezone.utc).isoformat(),
        operator=operator,
        notes=f"Creo job {receipt.get('job_id', 'unavailable')}. "
        + (
            "External SI baseline."
            if baseline
            else "Analytic reference, uniform density 1000 kg/m³."
        ),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with output.open("x", encoding="utf8", newline="\n") as f:
        f.write(payload)
    try:
        errors = verify_file(output, repo_root=repo_root)
        if errors:
            raise ValueError(errors)
    except Exception:
        output.unlink()
        raise
    return record


async def live(fixture):
    from creo_mechdog import server

    for attempt in range(60):
        state = await server.creo_startup_status(retry=attempt == 0)
        if state["state"] == "ready":
            break
        if state["state"] in ("failed", "error"):
            raise RuntimeError(state)
        await asyncio.sleep(2)
    else:
        raise TimeoutError("Creo startup")
    digest = sha256_file(fixture)
    submission = await server.creo_execute_ir(
        ir_file=str(fixture.resolve()),
        model_name="l3_" + uuid.uuid4().hex[:12],
        verify_mode="final_reload",
    )
    if (
        not isinstance(submission, dict)
        or submission.get("status") == "busy"
        or not submission.get("job_id")
    ):
        raise RuntimeError(submission)
    job_id = submission["job_id"]
    print("job", job_id, flush=True)
    while True:
        job = await server.creo_get_job(job_id=job_id, detail="poll", limit=50, wait_seconds=60)
        if job.get("status") not in ("accepted", "pending", "queued", "running"):
            break
    measure(job)
    mass = await server.creo_get_mass_properties(model_id=job["model_id"], density_g_cm3=1.0)
    if not isinstance(mass, dict) or "volume_mm3" not in mass:
        raise RuntimeError(mass)
    if digest != sha256_file(fixture):
        raise ValueError("Fixture changed during run")
    job["ir_file"] = submission.get("ir_file")
    job["warnings"] = submission.get("warnings", []) + job.get("warnings", [])
    return job, mass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", nargs="+", type=Path)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cad-version", required=True)
    parser.add_argument("--operator", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--receipt", type=Path)
    mode.add_argument("--run-live", action="store_true")
    parser.add_argument("--mass-properties", type=Path)
    parser.add_argument("--inspection", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--approximated", action="store_true")
    parser.add_argument(
        "--source-cad",
        choices=["hand_authored"],
        help="Force hand_authored even for reviewed exports. Unverified inputs default to hand_authored.",
    )
    args = parser.parse_args()
    if len(args.fixtures) > 1 and (args.receipt or args.baseline):
        parser.error("One fixture per receipt or external baseline")
    if args.run_live and (args.mass_properties or args.inspection):
        parser.error("Live measurements cannot be overridden")
    failed = False
    for path in args.fixtures:
        fixture = args.repo_root / path
        fixture.resolve().relative_to(args.repo_root.resolve())
        if not args.baseline:
            analytic_baseline(sha256_file(fixture))
        source = evidence_source(sha256_file(fixture), args.source_cad)
        name = f"{datetime.now():%Y%m%d}-{fixture.stem}-{source}-creo.json"
        output = args.output_dir / name
        if output.exists():
            raise FileExistsError(output)
        if args.run_live:
            job, mass = asyncio.run(live(fixture))
        else:
            job = read(args.receipt)
            mass = read(args.mass_properties) if args.mass_properties else None
        record = generate(
            fixture,
            job,
            output,
            repo_root=args.repo_root,
            cad_version=args.cad_version,
            operator=args.operator,
            source_cad=args.source_cad,
            baseline=args.baseline,
            mass_properties=mass,
            inspection=read(args.inspection) if args.inspection else None,
            approximated=args.approximated,
        )
        print(output, record["result"])
        failed |= not record["result"].startswith("PASS_")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

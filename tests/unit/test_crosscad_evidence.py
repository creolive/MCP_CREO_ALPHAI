"""Offline crosscad-evidence/1 regression tests."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from crosscad_ir.evidence import verify_file

from tools.crosscad_evidence import FIXTURES, evidence_source, generate, main, measure


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fixture = self.root / "fixture.json"
        self.fixture.write_bytes(b'{"source_cad":"catia"}\r\n')
        self.output = self.root / "evidence" / "test.json"
        self.baseline = self.root / "baseline.json"
        self.baseline.write_text(
            json.dumps(
                dict(
                    volume_m3=1e-6,
                    surface_area_m2=6e-4,
                    center_of_mass_m=[0.005] * 3,
                    tight_bbox_m={"min": [0] * 3, "max": [0.01] * 3},
                )
            )
        )
        self.job = dict(
            status="succeeded",
            model_id="a",
            revision=1,
            result=dict(
                verify_mode="final_reload",
                saved_file_reloaded_and_verified=True,
                inspection_summary=dict(
                    volume_mm3=1000,
                    total_surface_area_mm2=600,
                    center_of_gravity=[5] * 3,
                    bounding_box_mm={"min": [0] * 3, "max": [10] * 3},
                ),
            ),
        )

    def run_case(self, **kwargs):
        return generate(
            self.fixture,
            self.job,
            self.output,
            repo_root=self.root,
            operator="test",
            cad_version="test",
            baseline=self.baseline,
            **kwargs,
        )

    def test_strict_and_hash(self):
        record = self.run_case()
        self.assertEqual(record["result"], "PASS_CORE_STRICT")
        self.assertEqual(len(record["metrics"]), 6)
        self.assertEqual(
            record["fixture_sha256"],
            hashlib.sha256(self.fixture.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        )
        self.assertEqual(verify_file(self.output, repo_root=self.root), [])
        with self.assertRaises(FileExistsError):
            self.run_case()
        self.fixture.write_bytes(b"{}")
        self.assertTrue(verify_file(self.output, repo_root=self.root))

    def test_unverified_source_is_hand_authored(self):
        for graph in (
            {},
            {"source_cad": "catia"},
            {"source_cad": "creo"},
            {"source_cad": "solidworks"},
        ):
            with self.subTest(graph=graph):
                self.fixture.write_text(json.dumps(graph))
                self.assertEqual(self.run_case()["link"]["source_cad"], "hand_authored")
                self.output.unlink()
        with self.assertRaises(ValueError):
            self.run_case(source_cad="catia")

    def test_reviewed_sources_and_override(self):
        for digest, case in FIXTURES.items():
            with self.subTest(case=case):
                expected = "solidworks" if case in ("F3", "F6") else "hand_authored"
                self.assertEqual(evidence_source(digest), expected)
                self.assertEqual(evidence_source(digest, "hand_authored"), "hand_authored")

    def test_cli_source_matches_filename(self):
        receipt = self.root / "receipt.json"
        receipt.write_text(json.dumps(self.job))
        args = [
            "crosscad_evidence",
            self.fixture.name,
            "--receipt",
            str(receipt),
            "--baseline",
            str(self.baseline),
            "--repo-root",
            str(self.root),
            "--operator",
            "test",
            "--cad-version",
            "test",
        ]
        digest = hashlib.sha256(self.fixture.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for extra, expected in [
            ([], "hand_authored"),
            (["--source-cad", "hand_authored"], "hand_authored"),
        ]:
            directory = self.root / str(len(extra))
            with (
                patch("sys.argv", [*args, "--output-dir", str(directory), *extra]),
                patch.dict(FIXTURES, {digest: "F3"} if extra else {}),
            ):
                self.assertEqual(main(), 0)
            (output,) = directory.iterdir()
            self.assertTrue(output.name.endswith(f"-{expected}-creo.json"))
            self.assertEqual(json.loads(output.read_text())["link"]["source_cad"], expected)
            self.assertEqual(verify_file(output, repo_root=self.root), [])

    def test_approximate(self):
        self.assertEqual(self.run_case(approximated=True)["result"], "PASS_APPROXIMATED")

    def test_receipt_digest(self):
        self.job["ir_file"] = {"sha256": "0" * 64}
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertFalse(self.output.exists())

    def test_failure(self):
        self.job["result"]["inspection_summary"]["volume_mm3"] = 800
        self.assertEqual(self.run_case()["result"], "FAIL")

    def test_reload_guard(self):
        for value in (False, None, 1, "true"):
            self.job["result"]["saved_file_reloaded_and_verified"] = value
            with self.assertRaises(ValueError):
                self.run_case()
        del self.job["result"]["saved_file_reloaded_and_verified"]
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertFalse(self.output.exists())

    def test_memory_and_failed(self):
        for key, value in (("verify_mode", "memory"), ("status", "failed")):
            with self.assertRaises(ValueError):
                measure(dict(self.job, **{key: value}))
        self.job["result"]["verify_mode"] = "memory"
        with self.assertRaises(ValueError):
            self.run_case(approximated=True)

    def test_tensor_and_revision(self):
        mp = dict(
            revision=1,
            density_g_cm3=1,
            inertia={"unit": "g*mm^2", "about_cg": {"tensor": [[1, 0, 0], [0, 2, 0], [0, 0, 3]]}},
        )
        self.assertAlmostEqual(measure(self.job, mp)["inertia_com_kg_m2"]["Izz"], 3e-9, places=16)
        with self.assertRaises(ValueError):
            measure(self.job, dict(mp, revision=2))

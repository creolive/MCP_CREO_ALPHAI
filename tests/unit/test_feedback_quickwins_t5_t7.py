"""BUG-375 / BUG-376 / BUG-377 unit tests for error text, trim receipt and skill drift guards."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

import creo_mechdog.server  # noqa: F401  # initialize server facade before importing its part module
from creo_mechdog import validation_errors as ve
from creo_mechdog.job_projection import SURFACE_TRIM_KEYS
from creo_mechdog.schema import validate_operations
from creo_mechdog.server_parts import tools_server

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import check_doc_drift  # noqa: E402


class NestedEntityDiscriminatorErrorTests(unittest.TestCase):
    def test_ir_arc_passed_to_sweep_profile_explains_kind_vs_type(self):
        ops = [
            {
                "op": "sweep",
                "label": "s1",
                "mode": "surface",
                "trajectory": "traj",
                "profile": [
                    {"kind": "arc", "cx": 0.0, "cy": 0.0, "x1": 1, "y1": 0, "x2": 0, "y2": 1}
                ],
            }
        ]
        with self.assertRaises(ValidationError) as ctx:
            validate_operations(ops)
        formatted = ve.operation_validation_error(
            ctx.exception, single_operation=False, operations=ops
        )
        text = str(formatted)
        self.assertIn("profile[0]", text)
        self.assertNotIn("An op field is required", text)
        self.assertIn("'type'", text)
        self.assertIn("kind='arc'", text)
        self.assertIn("kind/cx/cy", text)
        self.assertIn("center/radius", text)

    def test_ir_entity_in_sketch_entities_also_gets_type_hint(self):
        ops = [
            {
                "op": "sketch",
                "label": "s",
                "plane": "XY",
                "entities": [{"kind": "line", "start": [0, 0], "end": [1, 1]}],
            }
        ]
        with self.assertRaises(ValidationError) as ctx:
            validate_operations(ops)
        text = str(
            ve.operation_validation_error(ctx.exception, single_operation=False, operations=ops)
        )
        self.assertIn("entities[0]", text)
        self.assertIn("kind='line'", text)
        self.assertNotIn("An op field is required", text)

    def test_top_level_missing_op_keeps_legacy_message(self):
        ops = [{"label": "missing_op"}]
        with self.assertRaises(ValidationError) as ctx:
            validate_operations(ops)
        text = str(
            ve.operation_validation_error(ctx.exception, single_operation=False, operations=ops)
        )
        self.assertIn("An op field is required", text)

    def test_nested_missing_type_without_kind_gets_generic_type_message(self):
        ops = [
            {
                "op": "sketch",
                "label": "s",
                "plane": "XY",
                "entities": [{"center": [0, 0], "radius": 5}],
            }
        ]
        with self.assertRaises(ValidationError) as ctx:
            validate_operations(ops)
        text = str(
            ve.operation_validation_error(ctx.exception, single_operation=False, operations=ops)
        )
        self.assertIn("entities[0]", text)
        self.assertIn("'type'", text)
        self.assertNotIn("An op field is required", text)


class TrimReceiptSourceTests(unittest.TestCase):
    def test_native_source_adds_companion_fields_and_keeps_legacy(self):
        src = (ROOT / "native" / "surface_trim.cpp").read_text(encoding="utf-8")
        self.assertIn('details["kept_quilt_visit_code"] = (int)kept_visit_code;', src)
        self.assertIn(
            'details["kept_quilt_source"] = kept_source ? J(kept_source) : J(nullptr);', src
        )
        self.assertIn('details["kept_quilt_visit_code_name"]', src)
        self.assertIn('details["kept_quilt_source_note"]', src)
        self.assertIn('"PRO_TK_E_NOT_FOUND"', src)
        self.assertIn('std::string(kept_source) == "retrimmed_target_quilt_visit_failed"', src)
        self.assertIn("mirror(kind='quilt')", src)

    def test_compact_projection_whitelists_new_fields(self):
        self.assertIn("kept_quilt_visit_code_name", SURFACE_TRIM_KEYS)
        self.assertIn("kept_quilt_source_note", SURFACE_TRIM_KEYS)
        self.assertIn("kept_quilt_id", SURFACE_TRIM_KEYS)


class SkillStartupStaleAndDocBaselineTests(unittest.TestCase):
    def test_server_info_marks_skill_sync_stale_only_on_version_drift(self):
        async def _run_with_version(src_ver: str):
            with patch.object(tools_server, "_read_source_version", return_value=src_ver):
                with patch.object(
                    __import__("creo_mechdog.skill_sync", fromlist=["x"]),
                    "last_sync_state",
                    return_value={"status": "up_to_date", "version": tools_server._facade.VERSION},
                ):
                    return await tools_server.creo_server_info()

        fresh = asyncio.run(_run_with_version(tools_server._facade.VERSION))
        self.assertNotIn("startup_stale", fresh["skill_sync"])

        stale = asyncio.run(_run_with_version("9.99.99"))
        self.assertTrue(stale["skill_sync"]["startup_stale"])
        self.assertIn("restart MCP", stale["skill_sync"]["hint"])
        self.assertIn("skill:SKILL.md", stale["skill_sync"]["hint"])

    def test_check_doc_drift_skill_baseline_match_mismatch_and_missing(self):
        report = check_doc_drift.check_doc_drift(ROOT)
        self.assertEqual(report["skill_baseline_mismatches"], [])
        self.assertTrue(report["consistent"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Missing files -> no mismatch, consistent.
            r_missing = check_doc_drift.check_doc_drift(root)
            self.assertEqual(r_missing["skill_baseline_mismatches"], [])
            self.assertTrue(r_missing["consistent"])

            (root / "version.py").write_text('VERSION = "1.2.3"\n', encoding="utf-8")
            skill_dir = root / ".agents" / "skills" / "creo-modeling"
            skill_dir.mkdir(parents=True)
            sk_file = skill_dir / "SKILL.md"
            sk_file.write_text("基线版本 **1.2.3**（测试）\n", encoding="utf-8")
            r_ok = check_doc_drift.check_doc_drift(root)
            self.assertEqual(r_ok["skill_baseline_mismatches"], [])
            self.assertTrue(r_ok["consistent"])

            sk_file.write_text("基线版本 **1.2.2**（旧）\n", encoding="utf-8")
            r_bad = check_doc_drift.check_doc_drift(root)
            self.assertFalse(r_bad["consistent"])
            self.assertEqual(len(r_bad["skill_baseline_mismatches"]), 1)
            item = r_bad["skill_baseline_mismatches"][0]
            self.assertEqual(item["expected_version"], "1.2.3")
            self.assertEqual(item["actual_version"], "1.2.2")

            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "check_doc_drift.py"), "--root", str(root)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn('"skill_baseline_mismatches"', proc.stdout)


if __name__ == "__main__":
    unittest.main()

"""FEAT-257 regression tests for independently bound assembly evidence."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from creo_mechdog.crosscad.analysis_doc import canonical_payload_sha256
from creo_mechdog.crosscad.exporter import creo_baseline_to_geometric
from creo_mechdog.crosscad.reload_evidence import bind_instances, source_inertia, verified_export
from creo_mechdog.model_queries import inspect_page


class ReloadEvidenceTests(unittest.TestCase):
    def test_large_feature_can_be_read_without_summary(self):
        feature = dict(id=1, name="x" * 31000)
        model = dict(model_id="a", revision=1, inspection=dict(features=[feature]))
        opts = dict(detail="full", section="features", limit=1)
        with self.assertRaisesRegex(ValueError, "include_summary=false"):
            inspect_page(model, **opts)
        page = inspect_page(model, include_summary=False, **opts)
        self.assertEqual(page["data"]["features"], [feature])

    def receipts(self):
        raw = dict(read_only_export=True)
        saved = dict(
            job_id="write",
            status="succeeded",
            model_id="model",
            revision=1,
            result=dict(
                success=True,
                verify_mode="final_reload",
                saved_file_reloaded_and_verified=True,
                sha256="a" * 64,
            ),
        )
        query = dict(
            saved,
            job_id="read",
            readonly=True,
            result=dict(
                success=True,
                sha256="a" * 64,
                operations=[dict(op="export_ir_source", succeeded=True, ir_source=raw)],
            ),
        )
        return saved, query, raw

    def test_source_inertia_requires_matching_snapshot_and_units(self):
        saved, query, raw = self.receipts()
        raw.update(model_type="assembly", baseline={"volume_mm3": 123})
        entry = dict(source_meta=dict(snapshot_sha256=canonical_payload_sha256(raw)))
        inertia = dict(unit="mm^5", about_cg=dict(ixx=2, iyy=3, izz=4, ixy=0, ixz=0, iyz=0))
        query["result"]["inspection"] = dict(inertia=inertia)
        evidence = dict(saved=saved, export=query)
        self.assertEqual(source_inertia(entry, evidence)["inertia_com_kg_m2"]["Ixx"], 2e-15)
        inertia.update(
            principal_moments=[3, 2, 4], principal_axes=[[0, 1, 0], [1, 0, 0], [0, 0, 1]]
        )
        fields = source_inertia(entry, evidence)
        self.assertEqual(fields["principal_axes"][0], [1, 0, 0])
        fields["principal_axes"][1] = [1, 0, 0]
        with self.assertRaisesRegex(ValueError, "principal system"):
            creo_baseline_to_geometric(dict(source_cad="creo", **fields))
        self.assertNotIn("inertia", raw["baseline"])
        inertia["unit"] = "m^5"
        with self.assertRaisesRegex(ValueError, "units"):
            source_inertia(entry, evidence)
        raw["baseline"]["volume_mm3"] += 1
        with self.assertRaisesRegex(ValueError, "snapshot"):
            source_inertia(entry, evidence)

    def test_export_must_refer_to_same_saved_bytes_and_revision(self):
        saved, query, raw = self.receipts()
        self.assertIs(verified_export(saved, query), raw)
        for change in (
            dict(revision=2),
            dict(revision=True),
            dict(model_id="other"),
            dict(readonly=False),
            dict(job_id="write"),
            dict(result=dict(query["result"], sha256="b" * 64)),
        ):
            with self.assertRaises(ValueError):
                verified_export(saved, dict(query, **change))
        saved["result"]["verify_mode"] = "memory"
        with self.assertRaises(ValueError):
            verified_export(saved, query)

    def test_alias_digest_feature_and_revision_not_list_position(self):
        labels = ["n1", "n2"]
        nodes = [dict(type="component", id=n, source=dict(doc_key="leaf")) for n in labels]
        assembly = dict(kind="assembly", ir=dict(graph=dict(nodes=nodes)))
        docs = dict(root=assembly, leaf=dict(kind="part"))
        doc = dict(payload=dict(documents=docs, root="root"))
        registry = dict(leaf=dict(model_id="part", revision=3))
        aliases = {
            label: dict(
                op="assemble_component",
                source_model_id="part",
                source_revision=3,
                snapshot_name="snapshot",
                feature_id=fid,
            )
            for label, fid in zip(labels, [40, 43])
        }
        components = [dict(feature_id=fid, model_name="SNAPSHOT") for fid in [43, 40]]
        data = json.dumps(aliases).encode()
        digest = hashlib.sha256(data).hexdigest()
        job_id = "1" * 32
        result = dict(aliases_ref=dict(sha256=digest), inspection=dict(components=components))
        receipts = dict(root=dict(job_id=job_id, result=result))
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td) / job_id / "details"
            directory.mkdir(parents=True)
            path = directory / f"detail-aliases-{digest[:16]}.json"
            path.write_bytes(data)
            bind_instances(doc, receipts, registry, td)
            bindings = registry["leaf"]["reopened_instances"]
            self.assertEqual(bindings["root/n1"]["feature_id"], 40)
            self.assertEqual(bindings["root/n2"]["feature_id"], 43)
            registry["leaf"]["revision"] = 4
            with self.assertRaises(ValueError):
                bind_instances(doc, receipts, registry, td)
            registry["leaf"]["revision"] = 3
            components[0]["model_name"] = "OTHER"
            with self.assertRaises(ValueError):
                bind_instances(doc, receipts, registry, td)
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "digest"):
                bind_instances(doc, receipts, registry, td)

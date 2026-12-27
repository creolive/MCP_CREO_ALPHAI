"""Bind read-only Creo section exports to the verified revision they describe."""

from __future__ import annotations

import re
from typing import Any


def verified_export(saved: dict[str, Any], exported: dict[str, Any]) -> dict[str, Any]:
    """Require the same immutable file, model and revision on two successful jobs."""
    result = saved["result"]
    query = exported["result"]
    if not (
        saved["status"] == exported["status"] == "succeeded"
        and result.get("success") is True
        and result.get("verify_mode") == "final_reload"
        and result.get("saved_file_reloaded_and_verified") is True
        and saved.get("saved_file_reloaded_and_verified", True) is True
        and exported.get("readonly") is True
        and query.get("success") is True
        and saved["job_id"] != exported["job_id"]
        and saved["model_id"] == exported["model_id"]
        and saved["model_id"]
        and type(saved["revision"]) is int
        and type(exported["revision"]) is int
        and saved["revision"] > 0
        and saved["revision"] == exported["revision"]
        and re.fullmatch("[0-9a-f]{64}", result["sha256"])
        and result["sha256"] == query["sha256"]
    ):
        raise ValueError("Reopened export identity mismatch")
    (operation,) = query["operations"]
    if operation["op"] != "export_ir_source" or operation["succeeded"] is not True:
        raise ValueError("Expected one successful export_ir_source")
    raw = operation["ir_source"]
    if raw.get("read_only_export") is not True:
        raise ValueError("Expected read-only native export")
    return raw


def with_reopened_sections(saved: dict, exported: dict) -> dict:
    """Enrich a terminal receipt from the target only. Never consult source anchors."""
    from creo_mechdog.crosscad.exporter import _normalize_section_profile

    raw = verified_export(saved, exported)
    result = saved["result"]
    inspection = result["inspection"]
    names = {feature["id"]: feature["name"] for feature in inspection["features"]}
    sections = {}
    for feature in raw["features"]:
        section = feature.get("section") or {}
        anchors = section.get("region_anchors")
        if not anchors or not feature.get("extrude"):
            continue
        fid = feature["feat_id"]
        name = feature["feat_name"]
        key = name.lower()
        if not name or names.get(fid) != name or key in sections:
            raise ValueError("Ambiguous reopened feature identity")
        frame = section["frame"]
        gaps = []
        profile, _ = _normalize_section_profile(section, feat_id=fid, node_id=key, gaps=gaps)
        if gaps or not profile:
            raise ValueError(f"Unresolved reopened profile {name}")
        sections[key] = {
            "source": "reopened_feature_section",
            "entity_ref": f"{exported['job_id']}:{fid}",
            "model_id": saved["model_id"],
            "revision": saved["revision"],
            "frame_mm": [frame["origin_mm"], frame["xdir"], frame["ydir"]],
            "profile_m": profile,
            "selected_points_mm": [a["point_2d_mm"] for a in anchors],
        }
    enriched = dict(
        inspection,
        reopened_sections=sections,
        target_model_id=saved["model_id"],
        target_revision=saved["revision"],
    )
    return {**saved, "result": {**result, "inspection": enriched}}


def source_inertia(entry, evidence):
    """Recover missing assembly inertia only from the original export and its saved job."""
    from creo_mechdog.crosscad.analysis_doc import _sanitize_snapshot, canonical_payload_sha256
    from creo_mechdog.crosscad.exporter import build_creo_external_baseline

    saved = evidence["saved"]
    raw = verified_export(saved, evidence["export"])
    if (
        raw["model_type"] != "assembly"
        or canonical_payload_sha256(_sanitize_snapshot(raw))
        != entry["source_meta"]["snapshot_sha256"]
    ):
        raise ValueError("Assembly source snapshot mismatch")
    # Some earlier writes omitted inertia but the read-only export inspected
    # the same saved file. Both receipts were bound above before this fallback.
    inertia = (saved["result"].get("inspection") or {}).get("inertia")
    if inertia is None:
        inertia = evidence["export"]["result"]["inspection"]["inertia"]
    if inertia["unit"] != "mm^5":
        raise ValueError("Unexpected inertia units")
    normalized = build_creo_external_baseline(
        {**raw, "baseline": {**raw["baseline"], "inertia": inertia}}
    )
    if not normalized["inertia_com_kg_m2"]:
        raise ValueError("Incomplete assembly inertia")
    return {
        k: normalized[k]
        for k in ("inertia_com_kg_m2", "principal_moments_m5", "principal_axes")
        if k in normalized
    }


def bind_instances(doc, receipts, registry, jobs_root):
    """Join digest-checked committed aliases to actual reopened component features."""
    import hashlib
    import json
    from pathlib import Path

    docs = doc["payload"]["documents"]

    def walk(key, path):
        entry = docs[key]
        if entry["kind"] != "assembly":
            return
        receipt = receipts[key]
        result = receipt["result"]
        ref = result.get("aliases_ref")
        if not ref:
            return
        jid = receipt["job_id"]
        if not re.fullmatch("[0-9a-f]{32}", jid):
            raise ValueError("Invalid job ID")
        if not re.fullmatch("[0-9a-f]{64}", ref["sha256"]):
            raise ValueError("Invalid alias digest")
        directory = Path(jobs_root).resolve()
        alias_path = (
            directory / jid / "details" / ("detail-aliases-" + ref["sha256"][:16] + ".json")
        )
        if not alias_path.resolve().is_relative_to(directory):
            raise ValueError("Alias path outside jobs")
        content = alias_path.read_bytes()
        if hashlib.sha256(content).hexdigest() != ref["sha256"]:
            raise ValueError("Committed alias digest mismatch")
        aliases = json.loads(content)
        components = result["inspection"]["components"]
        by_id = {row["feature_id"]: row for row in components}
        if len(by_id) != len(components):
            raise ValueError("Duplicate component feature ID")
        for node in entry["ir"]["graph"]["nodes"]:
            if node["type"] != "component":
                continue
            label = node["id"]
            child = node["source"]["doc_key"]
            reg = registry[child]
            alias = aliases[label]
            actual = by_id.pop(alias["feature_id"])
            if (
                alias.get("op") != "assemble_component"
                or alias["source_model_id"] != reg["model_id"]
                or alias["source_revision"] != reg["revision"]
                or alias["snapshot_name"].casefold() != actual["model_name"].casefold()
            ):
                raise ValueError("Reopened component identity mismatch")
            child_path = path + "/" + label
            reg.setdefault("reopened_instances", {})[child_path] = dict(
                doc_key=child,
                model_id=reg["model_id"],
                revision=reg["revision"],
                snapshot_name=actual["model_name"],
                feature_id=actual["feature_id"],
            )
            walk(child, child_path)

    walk(doc["payload"]["root"], doc["payload"]["root"])

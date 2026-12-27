"""Checkpointed bottom-up staged assembly builder & resume runner (Stage 4C).

Runs full-tree preflight before creating the first model, persists atomic
checkpoint records (``payload_sha256``, ``job_id``, ``model_id``, ``revision``),
halts parent assemblies on any child failure/disconnect/revision drift, and
resumes in-flight jobs without duplicating models or binding stale revisions.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from creo_mechdog.crosscad.analysis_doc import plan_creo_analysis_assembly_build
from creo_mechdog.crosscad.assembly_map import compile_assembly_fixed

CHECKPOINT_SCHEMA_VERSION = "creo-asm-checkpoint/1"


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_ckpt_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _load_checkpoint(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Checkpoint at {path} is not a JSON object.")
    return raw


def run_staged_assembly_build(
    doc: dict[str, Any],
    checkpoint_path: Path | str,
    *,
    submit_part_fn: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    submit_assembly_fn: Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any]],
    poll_job_fn: Callable[[str], dict[str, Any]],
    verify_model_fn: Callable[[str, int], bool] | None = None,
    recheck_fn: Callable[[str], dict[str, Any]] | None = None,
    strict: bool = False,
    require_mates: bool = False,
    stop_after_doc_key: str | None = None,
) -> dict[str, Any]:
    """Execute or resume a bottom-up staged assembly build from ``creo-analysis/1``.

    Callbacks:
      - ``submit_part_fn(step, doc_entry) -> submit_receipt`` (must include ``job_id`` and ``status``)
      - ``submit_assembly_fn(step, compiled_ops) -> submit_receipt``
      - ``poll_job_fn(job_id) -> terminal_or_current_job_receipt``
      - ``verify_model_fn(model_id, expected_revision) -> bool`` (required to reuse completed definitions)
      - ``recheck_fn(job_id)`` supplies the same terminal receipt with independent readback.
    """
    ckpt_file = Path(checkpoint_path)

    # Step 0: full-tree preflight BEFORE creating any model or touching checkpoint.
    plan = plan_creo_analysis_assembly_build(doc, allow_placeholder_ids=True)
    if not plan.get("ok"):
        return {
            "ok": False,
            "status": "rejected",
            "error_code": plan.get("error_code") or "PREFLIGHT_REJECTED",
            "errors": plan.get("errors") or [],
            "gaps": plan.get("gaps") or [],
            "warnings": plan.get("warnings") or [],
            "native_called": False,
        }

    if require_mates and plan["counts"]["total_deferred_mates"]:
        return {
            "ok": False,
            "status": "rejected",
            "error_code": "DEFERRED_MATES",
            "native_called": False,
        }
    payload_sha256 = str(plan["payload_sha256"])
    root_key = str(plan["root"])
    build_order = list(plan["build_order"])
    steps_by_key = {s["doc_key"]: s for s in plan["steps"]}
    docs = (doc.get("payload") or {}).get("documents") or {}

    def reject(code, **details):
        return {
            "ok": False,
            "status": "halted",
            "error_code": code,
            "checkpoint_path": str(ckpt_file),
            **details,
        }

    try:
        ckpt = _load_checkpoint(ckpt_file)
    except (ValueError, OSError):
        return reject("INVALID_CHECKPOINT")

    if ckpt is not None:
        if ckpt.get("schema_version") != CHECKPOINT_SCHEMA_VERSION:
            return {
                "ok": False,
                "status": "failed",
                "error_code": "INVALID_CHECKPOINT_SCHEMA",
                "message": f"Unsupported checkpoint schema: {ckpt.get('schema_version')!r}",
                "native_called": False,
            }
        if ckpt.get("payload_sha256") != payload_sha256:
            return {
                "ok": False,
                "status": "failed",
                "error_code": "CHECKPOINT_INPUT_MISMATCH",
                "message": (
                    f"Checkpoint payload_sha256 ({ckpt.get('payload_sha256')}) does not match "
                    f"input ({payload_sha256}); refusing to mix builds."
                ),
                "native_called": False,
            }
        try:
            if (
                ckpt["root"] != root_key
                or ckpt["build_order"] != build_order
                or set(ckpt["steps"]) != set(build_order)
                or not isinstance(ckpt["completed_registry"], dict)
            ):
                return reject("INVALID_CHECKPOINT")
            for key in build_order:
                state = ckpt["steps"][key]
                if state["doc_key"] != key or state["kind"] != steps_by_key[key]["kind"]:
                    return reject("INVALID_CHECKPOINT")
                if state["status"] == "completed":
                    reg = ckpt["completed_registry"][key]
                    if (
                        state["saved_file_reloaded_and_verified"] is not True
                        or not state["model_id"]
                        or type(state["revision"]) is not int
                        or any(
                            state[k] != reg[k]
                            for k in ("model_id", "revision", "model_name")
                            if k in reg or k != "model_name"
                        )
                    ):
                        return reject("INVALID_CHECKPOINT")
                elif state["status"] == "unverified" and recheck_fn and strict:
                    proof = state.get("verification") or {}
                    if (
                        key in ckpt["completed_registry"]
                        or not state["job_id"]
                        or not state["model_id"]
                        or proof.get("saved_file_reloaded_and_verified") is not True
                        or proof.get("status") != "built_unverified"
                        or proof.get("job_id") != state["job_id"]
                        or proof.get("model_id") != state["model_id"]
                        or proof.get("payload_sha256") != payload_sha256
                        or type(proof.get("revision")) is not int
                    ):
                        return reject("RECONCILIATION_REQUIRED", failed_doc_key=key)
                elif state["status"] == "submitted" and state["job_id"]:
                    ckpt["completed_registry"].pop(key, None)
                elif (
                    state["status"] not in ("pending", "failed")
                    or key in ckpt["completed_registry"]
                ):
                    return reject(
                        "RECONCILIATION_REQUIRED", failed_doc_key=key, job_id=state.get("job_id")
                    )
        except (KeyError, TypeError, AttributeError):
            return reject("INVALID_CHECKPOINT")
    else:
        ckpt = {
            "schema_version": CHECKPOINT_SCHEMA_VERSION,
            "payload_sha256": payload_sha256,
            "root": root_key,
            "build_order": build_order,
            "steps": {
                dk: {
                    "doc_key": dk,
                    "kind": steps_by_key[dk]["kind"],
                    "status": "pending",
                    "job_id": None,
                    "model_id": None,
                    "model_name": None,
                    "revision": None,
                    "saved_file_reloaded_and_verified": False,
                    "error": None,
                }
                for dk in build_order
            },
            "completed_registry": {},
        }
        _write_json_atomic(ckpt_file, ckpt)

    def _finalize_job_receipt(
        dk: str, st: dict[str, Any], receipt: dict[str, Any]
    ) -> dict[str, Any] | None:
        def stop(code, state="unknown"):
            st.update(status=state, error=code)
            _write_json_atomic(ckpt_file, ckpt)
            return reject(code, failed_doc_key=dk, job_id=st.get("job_id"))

        if not isinstance(receipt, dict):
            return stop("RECONCILIATION_REQUIRED")
        terminal = receipt
        t_status = str(terminal.get("status") or "").lower()
        if t_status == "busy" and st["status"] == "submitting":
            st.update(status="pending", job_id=None)
            _write_json_atomic(ckpt_file, ckpt)
            return {**terminal, "ok": False, "isError": True, "failed_doc_key": dk}
        jid = terminal.get("job_id")
        if (
            not isinstance(jid, str)
            or not jid.strip()
            or (st.get("job_id") and jid != st["job_id"])
        ):
            return stop("JOB_IDENTITY_UNKNOWN")
        st["job_id"] = jid
        if terminal.get("model_id"):
            if st.get("model_id") and terminal["model_id"] != st["model_id"]:
                return stop("MODEL_IDENTITY_MISMATCH")
            st["model_id"] = terminal["model_id"]
        if t_status in ("queued", "running"):
            first = st["status"] == "submitting"
            st["status"] = "submitted"
            _write_json_atomic(ckpt_file, ckpt)
            if first:
                return poll_original(dk, st)
            return reject("JOB_PENDING", job_id=jid, failed_doc_key=dk)
        if t_status not in ("succeeded", "failed"):
            return stop("RECONCILIATION_REQUIRED")
        t_inner = terminal.get("result") if isinstance(terminal.get("result"), dict) else terminal
        key = "saved_file_reloaded_and_verified"
        flags = [obj[key] for obj in (terminal, t_inner) if key in obj]
        saved_ok = bool(flags) and all(v is True for v in flags)
        if any(
            t_inner.get(k, terminal.get(k)) != terminal.get(k)
            for k in ("job_id", "model_id", "revision", "status")
        ) or any(
            obj.get("doc_key", dk) != dk
            or obj.get("payload_sha256", payload_sha256) != payload_sha256
            for obj in (terminal, t_inner)
        ):
            return stop("EVIDENCE_IDENTITY_MISMATCH")
        if t_status != "succeeded":
            st["status"] = "failed"
            st["no_write"] = terminal.get("native_called") is False
            st["error"] = (
                f"JOB_{t_status.upper() or 'UNKNOWN'}: {terminal.get('message') or ''}".strip()
            )
            st["job_id"] = terminal.get("job_id") or st.get("job_id")
            _write_json_atomic(ckpt_file, ckpt)
            return {
                "ok": False,
                "status": "halted",
                "error_code": "CHILD_BUILD_FAILED",
                "failed_doc_key": dk,
                "job_id": st["job_id"],
                "message": st["error"],
                "checkpoint_path": str(ckpt_file),
                "completed_registry": dict(ckpt["completed_registry"]),
            }
        if not saved_ok:
            st["status"] = "unverified"
            st["error"] = "SAVED_RELOAD_NOT_VERIFIED"
            st["job_id"] = terminal.get("job_id") or st.get("job_id")
            _write_json_atomic(ckpt_file, ckpt)
            return {
                "ok": False,
                "status": "halted",
                "error_code": "CHILD_RELOAD_UNVERIFIED",
                "failed_doc_key": dk,
                "job_id": st["job_id"],
                "message": f"Child '{dk}' succeeded without saved_file_reloaded_and_verified=true.",
                "checkpoint_path": str(ckpt_file),
                "completed_registry": dict(ckpt["completed_registry"]),
            }
        mid = terminal.get("model_id")
        rev = terminal.get("revision")
        if not isinstance(mid, str) or not mid.strip() or type(rev) is not int or rev < 1:
            st["status"] = "unknown"
            st["error"] = "MISSING_MODEL_IDENTITY"
            _write_json_atomic(ckpt_file, ckpt)
            return {
                "ok": False,
                "status": "halted",
                "error_code": "MISSING_MODEL_IDENTITY",
                "failed_doc_key": dk,
                "message": f"Terminal receipt for '{dk}' lacked model_id or revision.",
                "checkpoint_path": str(ckpt_file),
                "completed_registry": dict(ckpt["completed_registry"]),
            }
        if (
            strict
            and steps_by_key[dk]["kind"] == "part"
            and steps_by_key[dk]["embedded_baseline_present"]
        ):
            from creo_mechdog.crosscad.analysis_doc import verify_analysis_baseline

            check = verify_analysis_baseline(
                doc,
                terminal,
                doc_key=dk,
                expected_job_id=jid,
                expected_model_id=mid,
                expected_revision=rev,
            )
            st["verification"] = check
            if check["status"] != "geometry_verified":
                return stop("CHILD_GEOMETRY_UNVERIFIED", "unverified")
        mname = terminal.get("model_name") or t_inner.get("model_name")
        st["status"] = "completed"
        st["job_id"] = terminal.get("job_id") or st.get("job_id")
        st["model_id"] = mid
        st["model_name"] = mname
        st["revision"] = int(rev)
        st["saved_file_reloaded_and_verified"] = True
        st["error"] = None
        reg_entry: dict[str, Any] = {"model_id": mid, "revision": int(rev)}
        if mname:
            reg_entry["model_name"] = str(mname)
        ckpt["completed_registry"][dk] = reg_entry
        _write_json_atomic(ckpt_file, ckpt)
        return None

    def poll_original(dk, st):
        try:
            polled = poll_job_fn(st["job_id"])
        except Exception as exc:
            return reject("POLL_INTERRUPTED", job_id=st["job_id"], message=str(exc))
        return _finalize_job_receipt(dk, st, polled)

    in_flight = [
        k for k in build_order if ckpt["steps"][k]["status"] in ("submitted", "unverified")
    ]
    if len(in_flight) > 1:
        return reject("INVALID_CHECKPOINT")
    resumed = None
    if in_flight:
        resumed = in_flight[0]
        index = build_order.index(resumed)
        if any(ckpt["steps"][k]["status"] != "completed" for k in build_order[:index]):
            return reject("INVALID_CHECKPOINT")
        st = ckpt["steps"][resumed]
        if st["status"] == "unverified":
            rev = st["verification"]["revision"]
            if not verify_model_fn or verify_model_fn(st["model_id"], rev) is not True:
                return reject("CHECKPOINT_REVISION_DRIFT", failed_doc_key=resumed)
            try:
                receipt = recheck_fn(st["job_id"])
            except (KeyError, ValueError, TypeError, OSError) as exc:
                return reject("INCOMPLETE_RUN_EVIDENCE", failed_doc_key=resumed, message=str(exc))
            if (
                not isinstance(receipt, dict)
                or receipt.get("status") != "succeeded"
                or type(receipt.get("revision")) is not int
                or receipt.get("revision") != rev
                or any(receipt.get(k) != st[k] for k in ("model_id", "job_id"))
            ):
                return reject("EVIDENCE_IDENTITY_MISMATCH", failed_doc_key=resumed)
            halt = _finalize_job_receipt(resumed, st, receipt)
        else:
            halt = poll_original(resumed, st)
        if halt is not None:
            return halt

    for dk in build_order:
        step = steps_by_key[dk]
        st = ckpt["steps"][dk]
        cur_status = st.get("status")

        if cur_status == "completed":
            if (
                strict
                and step["kind"] == "part"
                and step["embedded_baseline_present"]
                and (st.get("verification") or {}).get("status") != "geometry_verified"
            ):
                return reject("CHILD_GEOMETRY_UNVERIFIED", failed_doc_key=dk)
            if verify_model_fn is None and dk != resumed:
                return reject("REVISION_CHECK_REQUIRED", failed_doc_key=dk)
            if verify_model_fn is not None:
                mid = str(st.get("model_id") or "")
                rev = int(st.get("revision") or 0)
                if verify_model_fn(mid, rev) is not True:
                    st["error"] = "CHECKPOINT_REVISION_DRIFT"
                    _write_json_atomic(ckpt_file, ckpt)
                    return {
                        "ok": False,
                        "status": "halted",
                        "error_code": "CHECKPOINT_REVISION_DRIFT",
                        "failed_doc_key": dk,
                        "model_id": mid,
                        "expected_revision": rev,
                        "message": f"Already-built model '{dk}' ({mid}@{rev}) drifted or is missing.",
                        "checkpoint_path": str(ckpt_file),
                        "completed_registry": dict(ckpt["completed_registry"]),
                    }
            if stop_after_doc_key == dk:
                return {
                    "ok": True,
                    "status": "paused",
                    "paused_after_doc_key": dk,
                    "checkpoint_path": str(ckpt_file),
                    "completed_registry": dict(ckpt["completed_registry"]),
                }
            continue

        if cur_status == "failed" and st.get("no_write") is not True:
            return reject("RECONCILIATION_REQUIRED", failed_doc_key=dk, job_id=st.get("job_id"))
        # Ensure every dependency is completed before building parent
        for dep_key in step.get("dependencies") or []:
            if dep_key not in ckpt["completed_registry"]:
                return {
                    "ok": False,
                    "status": "halted",
                    "error_code": "DEPENDENCY_NOT_COMPLETED",
                    "failed_doc_key": dk,
                    "missing_dependency": dep_key,
                    "checkpoint_path": str(ckpt_file),
                    "completed_registry": dict(ckpt["completed_registry"]),
                }

        if step["kind"] == "assembly":
            asm_graph = (docs[dk].get("ir") or {}).get("graph") or {}
            sub_reg = {
                dep_k: dict(ckpt["completed_registry"][dep_k])
                for dep_k in (step.get("dependencies") or [])
            }
            compiled_asm = compile_assembly_fixed(asm_graph, sub_reg)
        st.update(status="submitting", job_id=None, model_id=None)
        _write_json_atomic(ckpt_file, ckpt)
        try:
            if step["kind"] == "assembly":
                receipt = submit_assembly_fn(step, compiled_asm.operations)
            else:
                receipt = submit_part_fn(step, docs[dk])
        except Exception as exc:
            return reject("SUBMISSION_UNKNOWN", failed_doc_key=dk, message=str(exc))

        halt = _finalize_job_receipt(dk, st, receipt)
        if halt is not None:
            return halt

        if stop_after_doc_key == dk:
            return {
                "ok": True,
                "status": "paused",
                "paused_after_doc_key": dk,
                "checkpoint_path": str(ckpt_file),
                "completed_registry": dict(ckpt["completed_registry"]),
            }

    return {
        "ok": True,
        "status": "completed",
        "root": root_key,
        "payload_sha256": payload_sha256,
        "build_order": build_order,
        "checkpoint_path": str(ckpt_file),
        "completed_registry": dict(ckpt["completed_registry"]),
        "steps": dict(ckpt["steps"]),
        "geometry_status": "built_unverified",
        "mates": {
            "applied": [],
            "deferred": [m for step in plan["steps"] for m in step.get("deferred_mates", [])],
        },
        "placement": "fixed",
    }


def run_analysis_file(
    path,
    *,
    checkpoint_path=None,
    require_mates=False,
    reopened_receipts=None,
    source_receipts=None,
    jobs_root=None,
    **callbacks,
):
    """Preflight by default. Explicit callbacks enable staged execution only.

    For offline verification pass reopened_receipts keyed by document and the
    checkpoint. jobs_root locates committed alias attachments. Older assemblies
    missing inertia can supply source_receipts[doc_key] with saved and export
    job receipts for the exact source snapshot.
    """
    from creo_mechdog.crosscad.__main__ import _read_strict_json

    doc = _read_strict_json(Path(path))
    if not isinstance(doc, dict):
        raise ValueError("Analysis JSON top level must be an object.")
    if reopened_receipts is not None:
        if callbacks or checkpoint_path is None:
            raise ValueError("Verification requires a checkpoint and no write callbacks")
        return _verify_run(
            doc, Path(checkpoint_path), reopened_receipts, require_mates, source_receipts, jobs_root
        )
    if source_receipts is not None or jobs_root is not None:
        raise ValueError("Source evidence and job attachments require reopened receipts")
    if not callbacks:
        plan = plan_creo_analysis_assembly_build(doc, allow_placeholder_ids=True)
        if plan.get("ok") and require_mates and plan["counts"]["total_deferred_mates"]:
            plan.update(ok=False, status="rejected", error_code="DEFERRED_MATES")
        return plan
    if checkpoint_path is None or Path(path).resolve() == Path(checkpoint_path).resolve():
        raise ValueError("Separate checkpoint path required")
    return run_staged_assembly_build(
        doc, checkpoint_path, strict=True, require_mates=require_mates, **callbacks
    )


def _verify_run(doc, checkpoint_path, receipts, require_mates, source_receipts, jobs_root):
    """Verify a completed run with original terminal receipts, without writes."""
    from creo_mechdog.crosscad.analysis_doc import verify_analysis_baseline
    from creo_mechdog.crosscad.assembly_map import verify_reopened_assembly_instances
    from creo_mechdog.crosscad.reload_evidence import bind_instances
    from creo_mechdog.paths import SOURCE_PATHS

    plan = plan_creo_analysis_assembly_build(doc, allow_placeholder_ids=True)
    if not plan.get("ok"):
        return plan

    def missing(reason):
        return dict(ok=False, status="built_unverified", reason=reason, native_called=False)

    try:
        state = _load_checkpoint(checkpoint_path)
        if (
            not state
            or state["schema_version"] != CHECKPOINT_SCHEMA_VERSION
            or state["payload_sha256"] != plan["payload_sha256"]
            or state["build_order"] != plan["build_order"]
        ):
            return missing("CHECKPOINT_INPUT_MISMATCH")
        inspections = {}
        checks = {}
        for step in plan["steps"]:
            dk = step["doc_key"]
            st = state["steps"][dk]
            reg = state["completed_registry"][dk]
            if (
                st["status"] != "completed"
                or st["saved_file_reloaded_and_verified"] is not True
                or not st["job_id"]
                or any(st[k] != reg[k] for k in ("model_id", "revision"))
            ):
                return missing("CHECKPOINT_IDENTITY_MISMATCH")
            receipt = receipts[dk]
            checks[dk] = verify_analysis_baseline(
                doc,
                receipt,
                doc_key=dk,
                expected_model_id=reg["model_id"],
                expected_revision=reg["revision"],
                expected_job_id=st["job_id"],
                source_evidence=(source_receipts or {}).get(dk),
            )
            if step["kind"] == "assembly":
                inspections[dk] = receipt.get("result", receipt)["inspection"]
        bind_instances(doc, receipts, state["completed_registry"], jobs_root or SOURCE_PATHS.jobs)
        pose = verify_reopened_assembly_instances(
            doc,
            inspections,
            built_registry=state["completed_registry"],
            saved_reloaded=all(
                v.get("saved_file_reloaded_and_verified") is True for v in checks.values()
            ),
            require_mates=require_mates,
        )
    except (KeyError, ValueError, TypeError, OSError, AttributeError):
        return missing("INCOMPLETE_RUN_EVIDENCE")
    failed = pose["status"] == "failed" or any(v["status"] == "failed" for v in checks.values())
    ok = (
        not failed
        and not require_mates
        and pose["status"] == "geometry_verified"
        and all(
            v["status"] == "geometry_verified"
            or (k in inspections and v.get("reason") == "INSTANCE_REFERENCES_AND_POSES_REQUIRED")
            for k, v in checks.items()
        )
    )
    return dict(
        ok=ok,
        status="failed" if failed else "geometry_verified" if ok else "built_unverified",
        native_called=False,
        documents=checks,
        instances=pose,
        mates=pose["mates"],
        payload_sha256=plan["payload_sha256"],
    )

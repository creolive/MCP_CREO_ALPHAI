// body_quilt_delete.cpp - v0.122.0: native delete_body (PRO_FEAT_REMOVEBODY)
// and delete_quilt (PRO_FEAT_RM_SURF) operations.
//
// SDK headers verified against Creo 10.0.0.0 protoolkit/includes:
// - ProRemoveBody.h: PRO_E_FEATURE_TYPE = PRO_FEAT_REMOVEBODY (1307),
//                    PRO_E_STD_FEATURE_NAME, PRO_E_BODY_SELECT (PRO_BODY).
// - ProRemoveSurf.h: PRO_E_FEATURE_TYPE = PRO_FEAT_RM_SURF (1243),
//                    PRO_E_STD_FEATURE_NAME, PRO_E_RM_SURF_REF_TYPE,
//                    PRO_E_RM_SURF_ATTACH_TYPE, PRO_E_RM_SURF_SRF_REFS ->
//                    PRO_E_STD_SURF_COLLECTION_APPL, PRO_E_RM_SURF_LEAVE_OPEN_OPT.
#include "pch.h"
#include "toolkit_raii.h"
#include "generic_api.h"
#include "generic_internal.h"
#include "inspection_units.h"
#include "assembly_units.h"
#include "quilt_query.h"
#include "surface_measure.h"
#include <ProRemoveBody.h>
#include <ProRemoveSurf.h>
#include <ProSolidBody.h>
#include <ProSrfcollection.h>
#include <ProQuilt.h>
#include <set>
#include <vector>

namespace {

std::vector<int> collect_active_body_ids() {
    std::vector<int> ids;
    ProSolidBody *list = nullptr;
    if (ProSolidBodiesCollect((ProSolid)board, &list) != PRO_TK_NO_ERROR || !list)
        return ids;
    int count = 0;
    ProArraySizeGet((ProArray)list, &count);
    for (int i = 0; i < count; ++i) {
        if (list[i].owner != board || list[i].type != PRO_BODY)
            continue;
        ProSolidBodyState state = PRO_BODY_STATE_NONE;
        if (ProSolidBodyStateGet(&list[i], &state) == PRO_TK_NO_ERROR &&
            state == PRO_BODY_STATE_ACTIVE)
            ids.push_back(list[i].id);
    }
    ProArrayFree((ProArray *)&list);
    return ids;
}

bool is_active_body_id(int target_id, const std::vector<int> &active_ids) {
    return std::find(active_ids.begin(), active_ids.end(), target_id) != active_ids.end();
}

std::vector<int> resolve_delete_body_targets(const J &op, const std::vector<int> &active_ids) {
    std::vector<int> targets;
    std::set<int> seen;
    auto push_id = [&](int id) {
        if (id < 0)
            throw std::runtime_error("delete_body target body_id must be a nonnegative integer");
        if (!is_active_body_id(id, active_ids))
            throw std::runtime_error(
                "delete_body target body_id " + std::to_string(id) +
                " is not an active body in this model (already consumed, missing, or empty)");
        if (seen.insert(id).second)
            targets.push_back(id);
    };
    auto push_label = [&](const std::string &lbl) {
        if (lbl.empty())
            throw std::runtime_error("delete_body body_label must be non-empty");
        push_id(resolve_body_label_to_id(lbl));
    };

    if (op.contains("body_label") && op["body_label"].is_string())
        push_label(op["body_label"].get<std::string>());
    if (op.contains("body_id") && op["body_id"].is_number_integer())
        push_id(op["body_id"].get<int>());
    if (op.contains("bodies") && op["bodies"].is_array()) {
        for (const auto &entry : op["bodies"]) {
            if (entry.is_string())
                push_label(entry.get<std::string>());
            else if (entry.is_number_integer())
                push_id(entry.get<int>());
            else if (entry.is_object()) {
                if (entry.contains("label") && entry["label"].is_string())
                    push_label(entry["label"].get<std::string>());
                else if (entry.contains("id") && entry["id"].is_number_integer())
                    push_id(entry["id"].get<int>());
                else
                    throw std::runtime_error(
                        "delete_body bodies[] object must contain 'label' or 'id'");
            } else {
                throw std::runtime_error("delete_body bodies[] entries must be label or id");
            }
        }
    }
    if (targets.empty())
        throw std::runtime_error(
            "delete_body requires at least one target via body_label, body_id, or bodies");
    return targets;
}

struct QuiltSurfaceList {
    std::vector<int> ids;
    ProError error = PRO_TK_NO_ERROR;
};

ProError collect_quilt_surface_cb(ProSurface surface, ProError status, ProAppData data) {
    auto *out = (QuiltSurfaceList *)data;
    if (status != PRO_TK_NO_ERROR) {
        out->error = status;
        return PRO_TK_NO_ERROR;
    }
    int sid = -1;
    if (ProSurfaceIdGet(surface, &sid) == PRO_TK_NO_ERROR && sid >= 0)
        out->ids.push_back(sid);
    return PRO_TK_NO_ERROR;
}

std::vector<int> collect_quilt_ids(const InspectionLengthUnits &units,
                                   const MillimeterScale &scale) {
    std::vector<int> ids;
    J collected = collect_model_quilts((ProSolid)board, units, scale);
    for (const auto &rec : collected["records"]) {
        if (rec.contains("quilt_id") && rec["quilt_id"].is_number_integer())
            ids.push_back(rec["quilt_id"].get<int>());
    }
    std::sort(ids.begin(), ids.end());
    return ids;
}

double safe_solid_volume_mm3(bool *ok_out) {
    VolumeProbe probe = probe_volume();
    if (ok_out)
        *ok_out = (probe.code == PRO_TK_NO_ERROR && probe.finite);
    if (probe.code != PRO_TK_NO_ERROR || !probe.finite)
        return 0.0;
    auto units = inspect_length_units(board);
    auto scale = length_scale_to_mm(board, units);
    if (!scale.known || !(scale.scale > 0.0)) {
        if (ok_out)
            *ok_out = false;
        return 0.0;
    }
    return probe.native_volume * scale.scale * scale.scale * scale.scale;
}

void add_quilt_srfs_collection(ProElement coll_elem, int quilt_id) {
    ProCollection coll = nullptr;
    CK(ProSrfcollectionAlloc(&coll));
    try {
        mechdog::raii::ProSelectionHandle sel(selection(quilt_id, PRO_QUILT));
        ProReference ref_handle = nullptr;
        CK(ProSelectionToReference(sel.get(), &ref_handle));
        ProSrfcollref cr = nullptr;
        CK(ProSrfcollrefAlloc(PRO_SURFCOLL_REF_SINGLE, ref_handle, &cr));
        ProSrfcollinstr instr = nullptr;
        CK(ProSrfcollinstrAlloc(PRO_SURFCOLL_QUILT_SRFS, PRO_B_TRUE, &instr));
        CK(ProSrfcollinstrReferenceAdd(instr, cr));
        CK(ProSrfcollectionInstructionAdd(coll, instr));
        CK(ProElementCollectionSet(coll_elem, coll));
        ProCollectionFree(&coll);
    } catch (...) {
        if (coll)
            ProCollectionFree(&coll);
        throw;
    }
}

int count_non_empty_quilts(const InspectionLengthUnits &units, const MillimeterScale &scale) {
    int count = 0;
    J collected = collect_model_quilts((ProSolid)board, units, scale);
    for (const auto &rec : collected["records"]) {
        if (rec.contains("face_count") && rec["face_count"].is_number_integer() &&
            rec["face_count"].get<int>() > 0)
            ++count;
    }
    return count;
}

} // namespace

void generic_delete_body(const J &op) {
    const std::vector<int> before_ids = collect_active_body_ids();
    const std::vector<int> target_ids = resolve_delete_body_targets(op, before_ids);
    bool vol_before_ok = false;
    const double vol_before = safe_solid_volume_mm3(&vol_before_ok);

    ProElement root = node(nullptr, PRO_E_FEATURE_TREE);
    integer(root, PRO_E_FEATURE_TYPE, PRO_FEAT_REMOVEBODY);
    text(root, PRO_E_STD_FEATURE_NAME, wide(op["label"]).c_str());

    if (target_ids.size() == 1) {
        mechdog::raii::ProSelectionHandle s(selection(target_ids[0], PRO_BODY));
        ref(root, PRO_E_BODY_SELECT, s.get());
    } else {
        mechdog::raii::ProArrayHandle<ProReference> values;
        CK(values.allocate((int)target_ids.size()));
        for (size_t i = 0; i < target_ids.size(); ++i) {
            mechdog::raii::ProSelectionHandle s(selection(target_ids[i], PRO_BODY));
            CK(ProSelectionToReference(s.get(), &values[(int)i]));
        }
        CK(ProElementReferencesSet(node(root, PRO_E_BODY_SELECT), values.get()));
    }

    ProFeature f = {};
    try {
        f = create(root);
    } catch (...) {
        ProElementFree(&root);
        throw;
    }
    ProElementFree(&root);

    ProFeatStatus status = PRO_FEAT_ACTIVE;
    CK(ProFeatureStatusGet(&f, &status));
    const std::vector<int> after_ids = collect_active_body_ids();
    bool vol_after_ok = false;
    const double vol_after = safe_solid_volume_mm3(&vol_after_ok);

    J removed_arr = J::array();
    bool any_still_active = false;
    for (int tid : target_ids) {
        removed_arr.push_back(tid);
        if (is_active_body_id(tid, after_ids))
            any_still_active = true;
    }
    J before_arr = J::array();
    for (int id : before_ids)
        before_arr.push_back(id);
    J after_arr = J::array();
    for (int id : after_ids)
        after_arr.push_back(id);

    J details = {
        {"feature_id", (int)f.id},
        {"feature_status", (int)status},
        {"removed_body_ids", removed_arr},
        {"before_active_body_ids", before_arr},
        {"after_active_body_ids", after_arr},
        {"before_active_body_count", (int)before_ids.size()},
        {"after_active_body_count", (int)after_ids.size()},
        {"volume_before_mm3", vol_before_ok ? J(vol_before) : J(nullptr)},
        {"volume_after_mm3", vol_after_ok ? J(vol_after) : J(nullptr)},
        {"volume_delta_mm3",
         (vol_before_ok && vol_after_ok) ? J(vol_after - vol_before) : J(nullptr)},
        {"target_bodies_removed", !any_still_active},
    };
    stage_operation_result(details);

    if (status != PRO_FEAT_ACTIVE)
        throw std::runtime_error("delete_body feature did not regenerate cleanly (status=" +
                                 std::to_string((int)status) + ")");
    if (any_still_active)
        throw std::runtime_error(
            "delete_body completed but at least one target body remained active");

    remember(op, f, {{"removed_body_ids", removed_arr}});
}

void generic_delete_quilt(const J &op) {
    auto units = inspect_length_units(board);
    auto scale = length_scale_to_mm(board, units);
    const std::vector<int> before_quilt_ids = collect_quilt_ids(units, scale);
    const int before_non_empty = count_non_empty_quilts(units, scale);

    ProSelection target_sel =
        resolve_quilt_reference(op.at("reference"), (ProSolid)board, units, scale);
    int target_quilt_id = quilt_selection_id(target_sel);
    ProSelectionFree(&target_sel);

    ProQuilt target_quilt = nullptr;
    ProError init_code = ProQuiltInit((ProSolid)board, target_quilt_id, &target_quilt);
    if (init_code != PRO_TK_NO_ERROR || !target_quilt)
        throw std::runtime_error("delete_quilt could not open quilt id " +
                                 std::to_string(target_quilt_id) + " (code " +
                                 std::to_string((int)init_code) + ")");

    MeasurementOutcome area_before = quilt_area_native(target_quilt);
    QuiltSurfaceList surf_list;
    ProError sv_code =
        ProQuiltSurfaceVisit(target_quilt, collect_quilt_surface_cb, nullptr, &surf_list);
    if (sv_code != PRO_TK_NO_ERROR || surf_list.error != PRO_TK_NO_ERROR || surf_list.ids.empty())
        throw std::runtime_error("delete_quilt could not enumerate surfaces of quilt id " +
                                 std::to_string(target_quilt_id) + " (visit code " +
                                 std::to_string((int)(sv_code ? sv_code : surf_list.error)) + ")");

    ProElement root = node(nullptr, PRO_E_FEATURE_TREE);
    integer(root, PRO_E_FEATURE_TYPE, PRO_FEAT_RM_SURF);
    text(root, PRO_E_STD_FEATURE_NAME, wide(op["label"]).c_str());
    integer(root, PRO_E_RM_SURF_REF_TYPE, PRO_RM_SURF_SRF_REF);
    integer(root, PRO_E_RM_SURF_ATTACH_TYPE, FM_RM_SURF_ATTACH_SAME);
    ProElement srf_refs = node(root, PRO_E_RM_SURF_SRF_REFS);
    ProElement coll_elem = node(srf_refs, PRO_E_STD_SURF_COLLECTION_APPL);
    add_quilt_srfs_collection(coll_elem, target_quilt_id);
    integer(root, PRO_E_RM_SURF_LEAVE_OPEN_OPT, PRO_B_TRUE);

    ProFeature f = {};
    try {
        f = create(root);
    } catch (...) {
        ProElementFree(&root);
        throw;
    }
    ProElementFree(&root);

    ProFeatStatus status = PRO_FEAT_ACTIVE;
    CK(ProFeatureStatusGet(&f, &status));
    const std::vector<int> after_quilt_ids = collect_quilt_ids(units, scale);
    const int after_non_empty = count_non_empty_quilts(units, scale);
    const bool still_exists = std::find(after_quilt_ids.begin(), after_quilt_ids.end(),
                                        target_quilt_id) != after_quilt_ids.end();
    double after_target_area_mm2 = 0.0;
    bool after_target_area_known = false;
    int after_target_face_count = 0;
    if (still_exists) {
        ProQuilt aq = nullptr;
        if (ProQuiltInit((ProSolid)board, target_quilt_id, &aq) == PRO_TK_NO_ERROR && aq) {
            MeasurementOutcome ao = quilt_area_native(aq);
            if (ao.available && scale.known) {
                after_target_area_mm2 = ao.value * scale.scale * scale.scale;
                after_target_area_known = true;
            }
            QuiltSurfaceList after_surfs;
            if (ProQuiltSurfaceVisit(aq, collect_quilt_surface_cb, nullptr, &after_surfs) ==
                PRO_TK_NO_ERROR)
                after_target_face_count = (int)after_surfs.ids.size();
        }
    }
    const bool target_removed =
        !still_exists ||
        (after_target_face_count == 0 && after_target_area_known && after_target_area_mm2 <= 1e-6);

    J removed_surfs = J::array();
    for (int sid : surf_list.ids)
        removed_surfs.push_back(sid);
    J before_arr = J::array();
    for (int id : before_quilt_ids)
        before_arr.push_back(id);
    J after_arr = J::array();
    for (int id : after_quilt_ids)
        after_arr.push_back(id);

    J details =
        area_fields_json(area_before, units, scale, "area_before_mm2", "area_before_status");
    details["feature_id"] = (int)f.id;
    details["feature_status"] = (int)status;
    details["target_quilt_id"] = target_quilt_id;
    details["removed_surface_ids"] = removed_surfs;
    details["removed_surface_count"] = (int)surf_list.ids.size();
    details["before_quilt_ids"] = before_arr;
    details["after_quilt_ids"] = after_arr;
    details["before_quilt_count"] = (int)before_quilt_ids.size();
    details["after_quilt_count"] = (int)after_quilt_ids.size();
    details["before_non_empty_quilt_count"] = before_non_empty;
    details["after_non_empty_quilt_count"] = after_non_empty;
    details["target_quilt_still_exists"] = still_exists;
    details["target_quilt_after_face_count"] = after_target_face_count;
    details["target_quilt_after_area_mm2"] =
        after_target_area_known ? J(after_target_area_mm2) : J(nullptr);
    details["target_quilt_removed"] = target_removed;
    stage_operation_result(details);

    if (status != PRO_FEAT_ACTIVE)
        throw std::runtime_error("delete_quilt feature did not regenerate cleanly (status=" +
                                 std::to_string((int)status) + ")");
    if (!target_removed)
        throw std::runtime_error("delete_quilt completed but target quilt id " +
                                 std::to_string(target_quilt_id) +
                                 " still exists with remaining geometry");

    remember(op, f, {{"removed_quilt_id", target_quilt_id}});
}

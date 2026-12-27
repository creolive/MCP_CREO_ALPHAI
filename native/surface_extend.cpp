// surface_extend.cpp - v0.122.0: native surface_extend (PRO_FEAT_EXTEND).
//
// Element tree empirically verified on live Creo 10.0.0.0 via
// PRO_FEAT_CR_INCOMPLETE_FEAT + ProFeatureElemtreeExtract:
//   PRO_E_FEATURE_TREE (386)
//     |-- PRO_E_FEATURE_TYPE (387) = PRO_FEAT_EXTEND (989)
//     |-- PRO_E_STD_FEATURE_NAME (1964)
//     |-- PRO_E_STD_CURVE_COLLECTION_APPL (2124) = ProCollection (boundary edges)
//     |-- PRO_E_SURF_EXTEND_TYPE (2127):
//     |     2 = "same"    (default; verified circular continuation on R=20 cylinder)
//     |     3 = "tangent" (verified linear tangent extension on R=20 cylinder)
//     |     (0 fails regen status=6; 1 returns create_code=-1 -> Fail-Closed)
//     |-- PRO_E_SURF_EXTEND_DIST_STATE (2128) = 1
//     |-- PRO_E_SURF_EXTEND_WAY_OF_MEASURING (2129) = 1
//     |-- PRO_E_SURF_EXTEND_FLIP (2212) = 1 (or -1 when flip=true)
//     |-- PRO_E_SURF_EXTEND_SINGLE_DIST_VALUE (2131) = distance (native units)
#include "pch.h"
#include "toolkit_raii.h"
#include "generic_api.h"
#include "generic_internal.h"
#include "inspection_units.h"
#include "assembly_units.h"
#include "quilt_query.h"
#include "surface_measure.h"
#include <ProCrvcollection.h>
#include <ProContour.h>
#include <ProEdge.h>
#include <ProQuilt.h>
#include <ProSurface.h>
#include <cmath>
#include <limits>
#include <map>
#include <set>
#include <utility>
#include <vector>

namespace {

constexpr int SURF_EXTEND_TYPE_SAME = 2;
constexpr int SURF_EXTEND_TYPE_TANGENT = 3;

struct BoundaryEdgeInfo {
    int id = -1;
    int face_references = 0;
    ProVector mid = {0.0, 0.0, 0.0};
    bool mid_ok = false;
    bool is_line = false;
};

struct BoundaryEdgeCollector {
    std::vector<BoundaryEdgeInfo> edges;
    std::map<int, size_t> index_by_id;
    int current_surface_id = -1;
    std::set<std::pair<int, int>> seen_edge_face;
};

ProError boundary_contour_edge_cb(ProEdge edge, ProError status, ProAppData data) {
    if (status != PRO_TK_NO_ERROR)
        return PRO_TK_NO_ERROR;
    auto *col = (BoundaryEdgeCollector *)data;
    int eid = -1;
    if (ProEdgeIdGet(edge, &eid) != PRO_TK_NO_ERROR || eid < 0)
        return PRO_TK_NO_ERROR;
    const bool new_face_ref = col->seen_edge_face.insert({eid, col->current_surface_id}).second;
    auto it = col->index_by_id.find(eid);
    if (it != col->index_by_id.end()) {
        if (new_face_ref)
            col->edges[it->second].face_references += 1;
        return PRO_TK_NO_ERROR;
    }
    BoundaryEdgeInfo info;
    info.id = eid;
    info.face_references = 1;
    ProEnttype etype = PRO_ENT_NONE;
    if (ProEdgeTypeGet(edge, &etype) == PRO_TK_NO_ERROR)
        info.is_line = (etype == PRO_ENT_LINE);
    if (ProEdgeXyzdataEval(edge, 0.5, info.mid, nullptr, nullptr, nullptr) == PRO_TK_NO_ERROR)
        info.mid_ok = true;
    col->index_by_id[eid] = col->edges.size();
    col->edges.push_back(info);
    return PRO_TK_NO_ERROR;
}

struct SurfaceContourCtx {
    ProSurface surface;
    BoundaryEdgeCollector *col;
};

ProError boundary_surface_contour_cb(ProContour contour, ProError status, ProAppData data) {
    if (status != PRO_TK_NO_ERROR)
        return PRO_TK_NO_ERROR;
    auto *ctx = (SurfaceContourCtx *)data;
    ProContourEdgeVisit(ctx->surface, contour, boundary_contour_edge_cb, nullptr, ctx->col);
    return PRO_TK_NO_ERROR;
}

ProError boundary_quilt_surface_cb(ProSurface surface, ProError status, ProAppData data) {
    if (status != PRO_TK_NO_ERROR)
        return PRO_TK_NO_ERROR;
    auto *col = (BoundaryEdgeCollector *)data;
    int sid = -1;
    ProSurfaceIdGet(surface, &sid);
    col->current_surface_id = sid;
    SurfaceContourCtx ctx{surface, col};
    ProSurfaceContourVisit(surface, boundary_surface_contour_cb, nullptr, &ctx);
    return PRO_TK_NO_ERROR;
}

std::vector<BoundaryEdgeInfo> collect_quilt_boundary_edges(int quilt_id) {
    BoundaryEdgeCollector col;
    ProQuilt q = nullptr;
    if (ProQuiltInit((ProSolid)board, quilt_id, &q) != PRO_TK_NO_ERROR || !q)
        return col.edges;
    ProQuiltSurfaceVisit(q, boundary_quilt_surface_cb, nullptr, &col);
    std::vector<BoundaryEdgeInfo> out;
    for (const auto &e : col.edges) {
        if (e.face_references == 1)
            out.push_back(e);
    }
    return out;
}

void add_edge_collection(ProElement coll_elem, const std::vector<int> &edge_ids) {
    ProCollection coll = nullptr;
    CK(ProCrvcollectionAlloc(&coll));
    try {
        for (int eid : edge_ids) {
            mechdog::raii::ProSelectionHandle sel(selection(eid, PRO_EDGE));
            ProReference ref_handle = nullptr;
            CK(ProSelectionToReference(sel.get(), &ref_handle));
            ProCrvcollinstr instr = nullptr;
            CK(ProCrvcollinstrAlloc(PRO_CURVCOLL_ADD_ONE_INSTR, &instr));
            CK(ProCrvcollinstrReferenceAdd(instr, ref_handle));
            CK(ProCrvcollectionInstructionAdd(coll, instr));
            CK(ProCrvcollinstrFree(instr));
        }
        CK(ProElementCollectionSet(coll_elem, coll));
        ProCollectionFree(&coll);
    } catch (...) {
        if (coll)
            ProCollectionFree(&coll);
        throw;
    }
}

int find_owner_quilt_for_edge(int edge_id, const InspectionLengthUnits &units,
                              const MillimeterScale &scale) {
    J quilts = collect_model_quilts((ProSolid)board, units, scale);
    for (const auto &rec : quilts["records"]) {
        if (!rec.contains("quilt_id") || !rec["quilt_id"].is_number_integer())
            continue;
        int qid = rec["quilt_id"].get<int>();
        BoundaryEdgeCollector col;
        ProQuilt q = nullptr;
        if (ProQuiltInit((ProSolid)board, qid, &q) != PRO_TK_NO_ERROR || !q)
            continue;
        ProQuiltSurfaceVisit(q, boundary_quilt_surface_cb, nullptr, &col);
        auto it = col.index_by_id.find(edge_id);
        if (it != col.index_by_id.end())
            return qid;
    }
    return -1;
}

std::vector<int> resolve_explicit_extend_edges(const J &op) {
    std::vector<int> edge_ids;
    std::set<int> seen;
    auto push_id = [&](int id) {
        if (id < 0)
            throw std::runtime_error("surface_extend edge id must be nonnegative");
        ProEdge edge = nullptr;
        ProError ec = ProEdgeInit((ProSolid)board, id, &edge);
        if (ec != PRO_TK_NO_ERROR || !edge)
            throw std::runtime_error("surface_extend edge id " + std::to_string(id) +
                                     " could not be initialized (ProError " +
                                     std::to_string((int)ec) + ")");
        if (seen.insert(id).second)
            edge_ids.push_back(id);
    };

    if (op.contains("edges") && op["edges"].is_array()) {
        for (const auto &item : op["edges"]) {
            if (item.is_number_integer()) {
                push_id(item.get<int>());
            } else if (item.is_object()) {
                ProSelection s = resolve(item);
                ProModelitem mi = {};
                CK(ProSelectionModelitemGet(s, &mi));
                ProSelectionFree(&s);
                if (mi.type != PRO_EDGE)
                    throw std::runtime_error("surface_extend edges[] must resolve to PRO_EDGE");
                push_id(mi.id);
            } else {
                throw std::runtime_error("surface_extend edges[] entry must be edge id or ref");
            }
        }
    } else if (op.contains("reference") && op["reference"].is_object()) {
        const J &ref_obj = op["reference"];
        if (ref_obj.value("kind", std::string()) == "edge") {
            push_id(ref_obj.at("id").get<int>());
        } else {
            ProSelection s = resolve(ref_obj);
            ProModelitem mi = {};
            CK(ProSelectionModelitemGet(s, &mi));
            ProSelectionFree(&s);
            if (mi.type != PRO_EDGE)
                throw std::runtime_error("surface_extend reference must resolve to an edge");
            push_id(mi.id);
        }
    }
    if (edge_ids.empty())
        throw std::runtime_error("surface_extend requires at least one boundary edge");
    return edge_ids;
}

int extend_type_code(const std::string &name) {
    if (name == "same")
        return SURF_EXTEND_TYPE_SAME;
    if (name == "tangent")
        return SURF_EXTEND_TYPE_TANGENT;
    throw std::runtime_error(
        "surface_extend extend_type '" + name +
        "' is not supported; Creo 10 verified modes are 'same' (2) and 'tangent' (3)");
}

} // namespace

void generic_surface_extend(const J &op) {
    auto units = inspect_length_units(board);
    auto scale = length_scale_to_mm(board, units);
    const std::string extend_type = op.value("extend_type", std::string("same"));
    const int type_code = extend_type_code(extend_type);

    int target_quilt_id = -1;
    if (op.contains("quilt") && op["quilt"].is_object()) {
        ProSelection qs = resolve_quilt_reference(op["quilt"], (ProSolid)board, units, scale);
        target_quilt_id = quilt_selection_id(qs);
        ProSelectionFree(&qs);
    }

    std::vector<int> edge_ids;
    if (target_quilt_id >= 0 && !op.contains("edges") && !op.contains("reference")) {
        const auto boundary_info = collect_quilt_boundary_edges(target_quilt_id);
        if (boundary_info.empty())
            throw std::runtime_error("surface_extend target quilt id " +
                                     std::to_string(target_quilt_id) +
                                     " has no one-sided boundary edges to extend");
        if (op.value("all_boundary_edges", false)) {
            for (const auto &e : boundary_info)
                edge_ids.push_back(e.id);
        } else if (op.contains("edge_near") && op["edge_near"].is_array() &&
                   op["edge_near"].size() == 3) {
            const double sc = scale.known ? scale.scale : 1.0;
            const double tx = op["edge_near"][0].get<double>() / sc;
            const double ty = op["edge_near"][1].get<double>() / sc;
            const double tz = op["edge_near"][2].get<double>() / sc;
            int best_id = -1;
            double best_d2 = std::numeric_limits<double>::infinity();
            for (const auto &e : boundary_info) {
                if (!e.mid_ok)
                    continue;
                const double dx = e.mid[0] - tx, dy = e.mid[1] - ty, dz = e.mid[2] - tz;
                const double d2 = dx * dx + dy * dy + dz * dz;
                if (d2 < best_d2) {
                    best_d2 = d2;
                    best_id = e.id;
                }
            }
            if (best_id < 0)
                throw std::runtime_error(
                    "surface_extend could not evaluate boundary edge midpoints");
            edge_ids.push_back(best_id);
        } else {
            throw std::runtime_error("surface_extend with quilt requires edge_near: [x, y, z] or "
                                     "all_boundary_edges: true");
        }
    } else {
        edge_ids = resolve_explicit_extend_edges(op);
        if (target_quilt_id < 0)
            target_quilt_id = find_owner_quilt_for_edge(edge_ids[0], units, scale);
        if (target_quilt_id >= 0) {
            const auto binfo = collect_quilt_boundary_edges(target_quilt_id);
            std::set<int> valid_ids;
            for (const auto &e : binfo)
                valid_ids.insert(e.id);
            for (int eid : edge_ids) {
                if (valid_ids.find(eid) == valid_ids.end())
                    throw std::runtime_error("surface_extend edge id " + std::to_string(eid) +
                                             " is not a one-sided boundary edge of quilt id " +
                                             std::to_string(target_quilt_id));
            }
        }
    }

    MeasurementOutcome area_before;
    RegionGeometry geom_before;
    if (target_quilt_id >= 0) {
        ProQuilt tq = nullptr;
        if (ProQuiltInit((ProSolid)board, target_quilt_id, &tq) == PRO_TK_NO_ERROR && tq) {
            area_before = quilt_area_native(tq);
            geom_before = quilt_region_geometry(tq);
        }
    }

    const double distance_mm = op.at("distance").get<double>();
    if (!std::isfinite(distance_mm) || distance_mm <= 0.0)
        throw std::runtime_error("surface_extend distance must be > 0 mm");
    const double dist_native = distance_mm / (scale.known ? scale.scale : 1.0);

    ProElement root = node(nullptr, PRO_E_FEATURE_TREE);
    integer(root, PRO_E_FEATURE_TYPE, PRO_FEAT_EXTEND);
    text(root, PRO_E_STD_FEATURE_NAME, wide(op["label"]).c_str());
    add_edge_collection(node(root, PRO_E_STD_CURVE_COLLECTION_APPL), edge_ids);
    integer(root, PRO_E_SURF_EXTEND_TYPE, type_code);
    integer(root, PRO_E_SURF_EXTEND_DIST_STATE, 1);
    integer(root, PRO_E_SURF_EXTEND_WAY_OF_MEASURING, 1);
    integer(root, PRO_E_SURF_EXTEND_FLIP, op.value("flip", false) ? -1 : 1);
    real(root, PRO_E_SURF_EXTEND_SINGLE_DIST_VALUE, dist_native);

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
    MeasurementOutcome area_after;
    RegionGeometry geom_after;
    if (target_quilt_id >= 0) {
        ProQuilt aq = nullptr;
        if (ProQuiltInit((ProSolid)board, target_quilt_id, &aq) == PRO_TK_NO_ERROR && aq) {
            area_after = quilt_area_native(aq);
            geom_after = quilt_region_geometry(aq);
        }
    }

    J details =
        area_fields_json(area_before, units, scale, "area_before_mm2", "area_before_status");
    J after = area_fields_json(area_after, units, scale, "area_after_mm2", "area_after_status");
    for (auto it = after.begin(); it != after.end(); ++it)
        details[it.key()] = it.value();
    if (area_before.available && area_after.available && scale.known) {
        details["area_delta_mm2"] =
            (area_after.value - area_before.value) * scale.scale * scale.scale;
    } else {
        details["area_delta_mm2"] = J(nullptr);
    }
    details["feature_id"] = (int)f.id;
    details["feature_status"] = (int)status;
    details["extend_type"] = extend_type;
    details["extend_type_code"] = type_code;
    details["distance_mm"] = distance_mm;
    details["selected_edge_ids"] = edge_ids;
    details["target_quilt_id"] = target_quilt_id >= 0 ? J(target_quilt_id) : J(nullptr);
    details["result_quilt_id"] = target_quilt_id >= 0 ? J(target_quilt_id) : J(nullptr);
    details["quilt_id"] = target_quilt_id >= 0 ? J(target_quilt_id) : J(nullptr);
    details["bbox_before_mm"] = region_bbox_json(geom_before, scale);
    details["bbox_after_mm"] = region_bbox_json(geom_after, scale);
    stage_operation_result(details);

    if (status != PRO_FEAT_ACTIVE)
        throw std::runtime_error(
            "surface_extend failed to regenerate (status=" + std::to_string((int)status) + ")");
    if (area_before.available && area_after.available && area_after.value <= area_before.value)
        throw std::runtime_error("surface_extend did not increase quilt area (before=" +
                                 std::to_string(area_before.value) +
                                 ", after=" + std::to_string(area_after.value) + " native units)");

    remember(op, f,
             {{"quilt_id", target_quilt_id >= 0 ? J(target_quilt_id) : J(nullptr)},
              {"result_quilt_id", target_quilt_id >= 0 ? J(target_quilt_id) : J(nullptr)}});
}

// generic_solid.cpp - DEV-004 P3: one domain of the generic job.
// The split of generic.cpp; shared symbols live in generic_internal.h.
#include "pch.h"
#include "display_freeze.h"
#include "toolkit_raii.h"
#include "generic_api.h"
#include "generic_internal.h"

static void validate_revolve_axis(const J &op) {
    if (!op.contains("axis"))
        return; // internal reference: the sketch's construction centerline
    const J &axis = op["axis"];
    std::string problem;
    if (!axis.is_object() || axis.empty())
        problem = "it is not a non-empty object";
    else if (!axis.contains("kind") || !axis["kind"].is_string())
        problem = "the kind key is missing or not a string";
    else if (axis["kind"] == "axis") {
        if (!axis.contains("id") || !axis["id"].is_number_integer() ||
            axis["id"].get<long long>() < 0)
            problem = "kind 'axis' requires a nonnegative integer id";
    } else if (axis["kind"] == "datum_axis_feature") {
        if (!axis.contains("label") || !axis["label"].is_string() ||
            axis["label"].get<std::string>().empty())
            problem = "kind 'datum_axis_feature' requires a nonempty label";
    } else if (axis["kind"] == "sketch_points") {
        auto valid_pt = [](const J &v) {
            return v.is_array() && v.size() == 2 && v[0].is_number() && v[1].is_number() &&
                   std::isfinite(v[0].get<double>()) && std::isfinite(v[1].get<double>());
        };
        if (!axis.contains("start_mm") || !axis.contains("end_mm") || !valid_pt(axis["start_mm"]) ||
            !valid_pt(axis["end_mm"]))
            problem = "kind 'sketch_points' requires finite 2D start_mm and end_mm points";
        else {
            double dx = axis["end_mm"][0].get<double>() - axis["start_mm"][0].get<double>();
            double dy = axis["end_mm"][1].get<double>() - axis["start_mm"][1].get<double>();
            if (hypot(dx, dy) < 1e-6)
                problem = "kind 'sketch_points' start_mm and end_mm must be distinct (>= 1e-6 mm)";
        }
    } else
        problem = "kind '" + axis["kind"].get<std::string>() + "' is not a revolve axis";
    if (!problem.empty())
        throw std::runtime_error(
            "Invalid revolve axis: " + problem +
            ". Use {\"kind\":\"datum_axis_feature\",\"label\":\"axis_label\"} (create that datum "
            "axis feature first), {\"kind\":\"axis\",\"id\":N} from model inspection, "
            "{\"kind\":\"sketch_points\",\"start_mm\":[u1,v1],\"end_mm\":[u2,v2]}, or omit "
            "axis to revolve about the sketch centerline (one construction centerline required)");
}
// FEAT-008/T09B: classify the resolved axis by provenance. ProAxisSurfaceGet
// reports the surface that owns the axis: an owning surface means the axis
// resolves from surface geometry (a cylinder/hole axis), while a datum axis
// has no owning surface. Unknown probes stay unknown.
static std::string classify_axis_provenance(int axis_id, ProError &surface_code) {
    ProAxis handle = nullptr;
    ProError init_code = ProAxisInit((ProSolid)board, axis_id, &handle);
    if (init_code) {
        surface_code = init_code;
        return "unknown";
    }
    ProSurface owner_surface = nullptr;
    surface_code = ProAxisSurfaceGet(board, handle, &owner_surface);
    if (surface_code == PRO_TK_NO_ERROR)
        return "surface";
    if (surface_code == PRO_TK_E_NOT_FOUND)
        return "datum_axis";
    return "unknown";
}
// DEV-093 / 0.27.0 feedback (T4): report how the explicit revolve axis sits
// with respect to the sketch plane it is paired with. Creo revolves about any
// line in space, so a non-coplanar axis is not an error by itself - the numbers
// exist because a regeneration refusal is otherwise a bare kernel sentence and
// the caller cannot tell an axis/plane mismatch from a bad profile. These
// thresholds only classify the report; they never admit or refuse a feature.
static constexpr double REVOLVE_AXIS_PLANE_DISTANCE_MM = 1e-6;
static constexpr double REVOLVE_AXIS_PLANE_ANGLE_DEG = 1e-3;

static J revolve_axis_plane_relation(const J &op, int axis_id, ProError axis_code) {
    J relation = {{"available", false},
                  {"source", "unavailable"},
                  {"reason", nullptr},
                  {"query_code", nullptr},
                  {"axis_origin_mm", nullptr},
                  {"axis_direction", nullptr},
                  {"plane_origin_mm", nullptr},
                  {"plane_normal", nullptr},
                  {"signed_distance_mm", nullptr},
                  {"origin_distance_mm", nullptr},
                  {"direction_angle_to_plane_deg", nullptr},
                  {"direction_angle_to_normal_deg", nullptr},
                  {"axis_lies_in_plane", nullptr},
                  {"thresholds",
                   {{"distance_mm", REVOLVE_AXIS_PLANE_DISTANCE_MM},
                    {"angle_deg", REVOLVE_AXIS_PLANE_ANGLE_DEG}}},
                  {"note",
                   "Measured axis geometry against the sketch alias frame. A non-coplanar axis "
                   "is not an error by itself and these numbers do not on their own show why "
                   "Creo refused the feature."}};
    if (axis_code || axis_id < 0) {
        relation["reason"] = "axis_unresolved";
        relation["query_code"] = axis_code;
        return relation;
    }
    ProGeomitem item = {};
    ProError item_code = ProModelitemInit(board, axis_id, PRO_AXIS, &item);
    if (item_code) {
        relation["reason"] = "axis_item_unavailable";
        relation["query_code"] = item_code;
        return relation;
    }
    AxisGeometry geometry = inspect_axis_geometry(&item);
    if (!geometry.known) {
        relation["reason"] = "axis_geometry_unreadable";
        relation["query_code"] = geometry.data_code;
        return relation;
    }
    const J *entry = op.contains("sketch") && op["sketch"].is_string()
                         ? alias_entry(op["sketch"].get<std::string>())
                         : nullptr;
    // A malformed alias degrades to "unavailable": this report is a diagnosis,
    // never a precondition of the feature.
    auto frame_vector = [](const J &value) {
        return value.is_array() && value.size() == 3 && value[0].is_number() &&
               value[1].is_number() && value[2].is_number();
    };
    if (!entry || !entry->contains("origin") || !entry->contains("normal") ||
        !frame_vector((*entry)["origin"]) || !frame_vector((*entry)["normal"])) {
        relation["reason"] = "sketch_alias_frame_unavailable";
        return relation;
    }
    const V plane_origin = vec((*entry)["origin"]);
    const V plane_normal = normalized(vec((*entry)["normal"]));
    const V axis_origin = {geometry.origin[0], geometry.origin[1], geometry.origin[2]};
    const V axis_direction = {geometry.direction[0], geometry.direction[1], geometry.direction[2]};
    const double signed_distance = dot(plane_normal, add(axis_origin, scale(plane_origin, -1.0)));
    const double along_normal = std::fabs(dot(axis_direction, plane_normal));
    const double half_pi = 3.14159265358979323846;
    const double angle_to_plane = std::asin(std::min(1.0, along_normal)) * 180.0 / half_pi;
    const double angle_to_normal = std::acos(std::min(1.0, along_normal)) * 180.0 / half_pi;
    relation.update(
        {{"available", true},
         {"source", "measured_axis_and_sketch_alias"},
         {"reason", nullptr},
         {"query_code", geometry.line_code ? J(*geometry.line_code) : J(geometry.data_code)},
         {"axis_origin_mm", J::array({axis_origin[0], axis_origin[1], axis_origin[2]})},
         {"axis_direction", J::array({axis_direction[0], axis_direction[1], axis_direction[2]})},
         {"plane_origin_mm", J::array({plane_origin[0], plane_origin[1], plane_origin[2]})},
         {"plane_normal", J::array({plane_normal[0], plane_normal[1], plane_normal[2]})},
         {"signed_distance_mm", signed_distance},
         {"origin_distance_mm", std::fabs(signed_distance)},
         {"direction_angle_to_plane_deg", angle_to_plane},
         {"direction_angle_to_normal_deg", angle_to_normal},
         {"axis_lies_in_plane", std::fabs(signed_distance) <= REVOLVE_AXIS_PLANE_DISTANCE_MM &&
                                    angle_to_plane <= REVOLVE_AXIS_PLANE_ANGLE_DEG}});
    return relation;
}

// The same numbers as one sentence, so a failed revolve does not require opening
// the operation record. Empty when the relation could not be measured.
std::string revolve_axis_plane_relation_text(const J &relation) {
    if (!relation.is_object() || !relation.value("available", false))
        return "";
    const J &ao = relation["axis_origin_mm"], &ad = relation["axis_direction"];
    const J &po = relation["plane_origin_mm"], &pn = relation["plane_normal"];
    char numbers[640];
    std::snprintf(
        numbers, sizeof(numbers),
        " Revolve axis (mm): origin (%.9g, %.9g, %.9g), direction (%.9g, %.9g, %.9g). Sketch "
        "plane (mm): origin (%.9g, %.9g, %.9g), normal (%.9g, %.9g, %.9g). The axis origin is "
        "%.9g mm from the plane, and the axis is %.9g deg out of the plane (%.9g deg from its "
        "normal). See revolve_axis_plane_relation in the operation result; these measured "
        "numbers do not on their own show why Creo refused the feature.",
        ao[0].get<double>(), ao[1].get<double>(), ao[2].get<double>(), ad[0].get<double>(),
        ad[1].get<double>(), ad[2].get<double>(), po[0].get<double>(), po[1].get<double>(),
        po[2].get<double>(), pn[0].get<double>(), pn[1].get<double>(), pn[2].get<double>(),
        relation["origin_distance_mm"].get<double>(),
        relation["direction_angle_to_plane_deg"].get<double>(),
        relation["direction_angle_to_normal_deg"].get<double>());
    return numbers;
}

// Preserve the original refusal text when a diagnosis has to be appended: a
// Toolkit code is thrown as an int, so a std::exception-only catch would lose it.
std::string native_exception_text(const std::exception_ptr &error) {
    try {
        std::rethrow_exception(error);
    } catch (const std::exception &typed) {
        return typed.what();
    } catch (ProError code) {
        return "native Toolkit error code " + std::to_string(code);
    } catch (...) {
        return "unrecognized native error";
    }
}

// FEAT-008/T09B: report the axis a revolve actually resolved to. Values come
// only from the executor's own queries (the created feature's axis geomitem,
// the explicit axis geomitem, ProAxisSurfaceGet provenance or the sketch
// section centerline); request parameters are never echoed as measured
// geometry and unknown stays null with raw query codes. Origin/direction are
// model coordinates for frame="model" and sketch section (u,v) coordinates
// for frame="sketch_local".
static J revolve_axis_report(const J &op, ProFeature &created, ProFeature &sketch_f,
                             int explicit_axis_id, ProError explicit_axis_code) {
    bool explicit_source = op.contains("axis") && !op.at("axis").is_null() &&
                           op.at("axis").value("kind", "") != "sketch_points";
    J report = {{"source", explicit_source ? "explicit" : "internal_centerline"},
                {"kind", "unknown"},
                {"id", nullptr},
                {"frame", nullptr},
                {"origin", nullptr},
                {"direction", nullptr},
                {"geometry_known", false},
                {"query_code", nullptr},
                {"resolution",
                 {{"feature_axis_query_code", nullptr},
                  {"axis_item_query_code", nullptr},
                  {"axis_surface_query_code", nullptr},
                  {"section_centerline_count", nullptr},
                  {"section_query_code", nullptr}}}};
    auto units = inspect_length_units(board);
    report["length_unit"] = length_unit_json(units, length_scale_to_mm(board, units));
    // The created revolve feature's own axis geomitem is the most direct
    // statement of the axis actually used.
    J axes = feature_axes(&created);
    report["resolution"]["feature_axis_query_code"] = axes["axes_query_code"];
    const J *feature_axis = nullptr;
    if (axes["datum_axes"].is_array() && axes["datum_axes"].size() == 1 &&
        axes["datum_axes"][0].is_object())
        feature_axis = &axes["datum_axes"][0];
    bool feature_known = feature_axis && feature_axis->contains("geometry_known") &&
                         (*feature_axis)["geometry_known"].is_boolean() &&
                         (*feature_axis)["geometry_known"].get<bool>();
    if (explicit_source) {
        report["resolution"]["axis_item_query_code"] = explicit_axis_code;
        if (explicit_axis_code || explicit_axis_id < 0)
            return report; // resolution failed: honest unknown, raw code kept
        report["id"] = explicit_axis_id;
        ProError surface_code = PRO_TK_NO_ERROR;
        report["kind"] = classify_axis_provenance(explicit_axis_id, surface_code);
        report["resolution"]["axis_surface_query_code"] = surface_code;
        ProGeomitem item = {};
        ProError item_code = ProModelitemInit(board, explicit_axis_id, PRO_AXIS, &item);
        AxisGeometry geometry;
        if (!item_code)
            geometry = inspect_axis_geometry(&item);
        else
            geometry.data_code = item_code;
        if (geometry.known) {
            report["origin"] = geometry.origin;
            report["direction"] = geometry.direction;
            report["frame"] = "model";
            report["geometry_known"] = true;
            report["query_code"] =
                geometry.line_code ? J(*geometry.line_code) : J(geometry.data_code);
        } else if (feature_known) {
            report["origin"] = (*feature_axis)["origin"];
            report["direction"] = (*feature_axis)["direction"];
            report["frame"] = "model";
            report["geometry_known"] = true;
            report["query_code"] = (*feature_axis)["data_query_code"];
        } else
            report["query_code"] = geometry.data_code;
        return report;
    }
    // Internal fallback: the axis decision came from the sketch's construction
    // centerline. Count only user-drawn centerlines so a silent pick stays
    // discoverable; when more than one true user centerline exists the chosen
    // one is not guessable, so id stays null and the caller must supply an
    // explicit axis (the count is reported either way).
    report["kind"] = "section_centerline";
    ProSection saved = nullptr;
    ProError copy_code = ProFeatureSectionCopy(&sketch_f, 0, &saved);
    if (copy_code) {
        report["resolution"]["section_query_code"] = copy_code;
    } else {
        // FEAT-008/T09B (10-31 live run): on the section copied from the
        // created sketch feature the system reference projections no longer
        // report themselves as projections (native log SECTION_CENTERLINE_PROBE
        // entity=3/4/9 is_projection=0 for a sketch with one drawn centerline),
        // so the probe below alone still counted 3. The sketch's own record is
        // authoritative for what the user drew: the ids it registered for
        // entities whose declared type is "centerline". When the record has no
        // centerline entry the projection probe stays the only classifier and
        // a failed probe keeps the entity counted (never silently dropped).
        std::set<int> user_centerlines;
        const J *sketch_meta =
            op.at("sketch").is_string() ? alias_entry(op.at("sketch").get<std::string>()) : nullptr;
        if (sketch_meta && sketch_meta->contains("entity_ids") &&
            sketch_meta->contains("geometry")) {
            const J &record_ids = sketch_meta->at("entity_ids");
            for (const J &e : sketch_meta->at("geometry"))
                if (e.is_object() && e.value("type", "") == "centerline" && e.contains("name") &&
                    record_ids.contains(e.at("name").get<std::string>()))
                    user_centerlines.insert(
                        record_ids.at(e.at("name").get<std::string>()).get<int>());
            if (sketch_meta->contains("revolve_centerline_id") &&
                sketch_meta->at("revolve_centerline_id").is_number_integer())
                user_centerlines.insert(sketch_meta->at("revolve_centerline_id").get<int>());
            log("SECTION_CENTERLINE_META drawn_user_lines=%zu\n", user_centerlines.size());
        }
        ProIntlist ids = nullptr;
        int count = 0;
        ProError ids_code = ProSectionEntityIdsGet(saved, &ids, &count);
        std::vector<int> centerlines;
        std::array<double, 2> start = {}, end = {};
        if (ids_code) {
            report["resolution"]["section_query_code"] = ids_code;
        } else {
            for (int index = 0; index < count; index++) {
                Pro2dEntdef *def = nullptr;
                if (ProSectionEntityGet(saved, ids[index], &def))
                    continue;
                if (def->type != PRO_2D_CENTER_LINE)
                    continue;
                // Sketch creation projects the orientation and anchor
                // references into the section (sketch()), and Creo stores
                // those system references as center-line entities too, so the
                // type alone does not identify a user centerline: the 10-29
                // live run counted 3 for one drawn line. An entity "created by
                // projection" (ProSectionEntityIsProjection, same filter as
                // the profile summary walk) is a system reference, never a
                // user line; a failed probe cannot classify, so the entity
                // stays counted instead of being silently dropped.
                ProBoolean is_projection = PRO_B_FALSE;
                ProError projection_code =
                    ProSectionEntityIsProjection(saved, ids[index], &is_projection);
                log("SECTION_CENTERLINE_PROBE entity=%d code=%d is_projection=%d\n", ids[index],
                    (int)projection_code, is_projection == PRO_B_TRUE ? 1 : 0);
                if (!user_centerlines.empty()) {
                    // The sketch record knows the drawn centerlines; every
                    // other section centerline is a system reference.
                    if (user_centerlines.find(ids[index]) == user_centerlines.end())
                        continue;
                } else if (!projection_code && is_projection == PRO_B_TRUE)
                    continue;
                if (centerlines.empty()) {
                    auto line = (Pro2dLinedef *)def;
                    start = {line->end1[0], line->end1[1]};
                    end = {line->end2[0], line->end2[1]};
                }
                centerlines.push_back(ids[index]);
            }
            report["resolution"]["section_centerline_count"] = (int)centerlines.size();
        }
        ProSectionFree(&saved);
        if (centerlines.size() == 1)
            report["id"] = centerlines[0];
        if (!feature_known && centerlines.size() == 1) {
            double dx = end[0] - start[0], dy = end[1] - start[1];
            double length = std::hypot(dx, dy);
            report["origin"] = J::array({start[0], start[1]});
            report["frame"] = "sketch_local";
            report["query_code"] = PRO_TK_NO_ERROR;
            if (std::isfinite(length) && length > 1e-12) {
                report["direction"] = J::array({dx / length, dy / length});
                report["geometry_known"] = true;
            }
        }
    }
    if (feature_known) {
        report["origin"] = (*feature_axis)["origin"];
        report["direction"] = (*feature_axis)["direction"];
        report["frame"] = "model";
        report["geometry_known"] = true;
        report["query_code"] = (*feature_axis)["data_query_code"];
    }
    return report;
}
J extrude_depth_report(ProFeature &f, const J &op);
// B2/F11: a zero-material cut publishes the geometry it actually used instead
// of asking the caller to guess it. The frame is read from the sketch alias
// (the same frame sketch() built), the depth from the created feature's own
// element tree, and the volumes from the regeneration comparison. Nothing is
// echoed from the request as a measurement; when the alias or the effective
// depth is unreadable the interval stays explicitly unavailable rather than
// being backfilled from op["depth"]. through_all has no finite interval.
#include "cut_diagnostics.h"
// mirror_draft_sweep.cpp defines get_path; the scope readback below needs it.
// get_path() is defined in mirror_draft_sweep.cpp; generic_api.h declares it.
// B4/F08: read the applied scope back from the created feature tree. The
// request is never echoed as the applied value: every unreadable step keeps
// applied_body_ids null and stores its own query code, and a receipt whose
// source cannot be read is not labelled "feature_tree".
static J feature_extent_mm_report(ProFeature *f) {
    struct ExtentAcc {
        bool has_any = false;
        int surface_count = 0;
        double min_pt[3] = {1e300, 1e300, 1e300};
        double max_pt[3] = {-1e300, -1e300, -1e300};
    } acc;
    ProFeatureGeomitemVisit(
        f, PRO_SURFACE,
        [](ProGeomitem *item, ProError status, ProAppData data) -> ProError {
            if (status != PRO_TK_NO_ERROR || !item)
                return PRO_TK_NO_ERROR;
            auto *a = (ExtentAcc *)data;
            ProSurface surf = nullptr;
            if (ProGeomitemToSurface(item, &surf) != PRO_TK_NO_ERROR || !surf)
                return PRO_TK_NO_ERROR;
            ProGeomitemdata *gdata = nullptr;
            if (ProSurfaceDataGet(surf, &gdata) != PRO_TK_NO_ERROR || !gdata)
                return PRO_TK_NO_ERROR;
            auto *p = gdata->data.p_surface_data;
            if (p) {
                bool finite_ok = true;
                for (int k = 0; k < 3; k++) {
                    if (!std::isfinite(p->xyz_min[k]) || !std::isfinite(p->xyz_max[k]))
                        finite_ok = false;
                }
                if (finite_ok) {
                    a->has_any = true;
                    a->surface_count++;
                    for (int k = 0; k < 3; k++) {
                        if (p->xyz_min[k] < a->min_pt[k])
                            a->min_pt[k] = p->xyz_min[k];
                        if (p->xyz_max[k] > a->max_pt[k])
                            a->max_pt[k] = p->xyz_max[k];
                    }
                }
            }
            ProGeomitemdataFree(&gdata);
            return PRO_TK_NO_ERROR;
        },
        nullptr, &acc);
    if (!acc.has_any)
        return nullptr;
    auto units = inspect_length_units(board);
    auto scale = length_scale_to_mm(board, units);
    double s = scale.known ? scale.scale : 1.0;
    return {{"min", J::array({acc.min_pt[0] * s, acc.min_pt[1] * s, acc.min_pt[2] * s})},
            {"max", J::array({acc.max_pt[0] * s, acc.max_pt[1] * s, acc.max_pt[2] * s})},
            {"surface_count", acc.surface_count}};
}

static J scope_applied_report(const J &op, ProFeature f, const J &before,
                              const std::vector<int> &resolved_ids) {
    J requested = J::array();
    for (int id : resolved_ids)
        requested.push_back(id);
    J report = {{"requested_body_ids", requested},
                {"applied_body_ids", nullptr},
                {"source", "feature_tree"},
                {"query_code", nullptr},
                {"non_target_bodies_unchanged", nullptr}};
    if (op.at("scope").contains("body_labels") && op.at("scope")["body_labels"].is_array())
        report["requested_body_labels"] = op.at("scope")["body_labels"];
    ProElement tree = nullptr;
    ProError code = ProFeatureElemtreeExtract(&f, nullptr, PRO_FEAT_EXTRACT_NO_OPTS, &tree);
    if (code == PRO_TK_NO_ERROR) {
        try {
            ProElement body = get_path(tree, J::array({PRO_E_BODY}));
            ProElement use_element = get_path(body, J::array({PRO_E_BODY_USE}));
            int use = PRO_BODY_USE_ALL;
            ProError use_code = ProElementIntegerGet(use_element, nullptr, &use);
            // A cut whose element no longer says "selected body" did not apply
            // the requested scope; success would claim geometry never scoped.
            if (use_code != PRO_TK_NO_ERROR)
                code = use_code;
            else if (use != PRO_BODY_USE_SELECTED)
                code = PRO_TK_BAD_INPUTS;
            else {
                ProElement select = get_path(body, J::array({PRO_E_BODY_SELECT}));
                ProReference *refs = nullptr;
                code = ProElementReferencesGet(select, nullptr, &refs);
                if (code == PRO_TK_NO_ERROR && refs) {
                    int rcount = 0;
                    code = ProArraySizeGet((ProArray)refs, &rcount);
                    J applied_ids = J::array();
                    for (int ri = 0; code == PRO_TK_NO_ERROR && ri < rcount; ri++) {
                        ProType type = PRO_TYPE_UNUSED;
                        int id = -1;
                        ProError type_code = ProReferenceTypeGet(refs[ri], &type);
                        ProError id_code = ProReferenceIdGet(refs[ri], &id);
                        code = type_code ? type_code : id_code;
                        if (code == PRO_TK_NO_ERROR && type != PRO_BODY)
                            code = PRO_TK_BAD_INPUTS;
                        if (code == PRO_TK_NO_ERROR)
                            applied_ids.push_back(id);
                    }
                    if (code == PRO_TK_NO_ERROR && !applied_ids.empty())
                        report["applied_body_ids"] = applied_ids;
                    else if (code == PRO_TK_NO_ERROR)
                        code = PRO_TK_BAD_INPUTS;
                    ProReferencearrayFree(refs);
                } else {
                    ProReference reference = nullptr;
                    code = ProElementReferenceGet(select, nullptr, &reference);
                    if (code == PRO_TK_NO_ERROR && reference) {
                        ProType type = PRO_TYPE_UNUSED;
                        int id = -1;
                        ProError type_code = ProReferenceTypeGet(reference, &type);
                        ProError id_code = ProReferenceIdGet(reference, &id);
                        code = type_code ? type_code : id_code;
                        // A same-numbered reference of another kind is not the body.
                        if (code == PRO_TK_NO_ERROR && type != PRO_BODY)
                            code = PRO_TK_BAD_INPUTS;
                        if (code == PRO_TK_NO_ERROR)
                            report["applied_body_ids"] = J::array({id});
                    } else if (code == PRO_TK_NO_ERROR)
                        code = PRO_TK_BAD_INPUTS;
                    if (reference)
                        ProReferenceFree(reference);
                }
            }
        } catch (ProError missing) {
            // get_path throws when the created feature has no such element;
            // that is an unreadable receipt, not a crash.
            code = missing;
        }
    }
    report["query_code"] = code;
    if (code != PRO_TK_NO_ERROR)
        report["source"] = "feature_tree_unreadable";
    if (tree)
        CK(ProFeatureElemtreeFree(&f, tree));
    if (report["applied_body_ids"].is_array())
        report["non_target_bodies_unchanged"] =
            non_target_bodies_unchanged(before, body_fingerprints(), requested);

    return report;
}

static J thin_material_side_probe(ProFeature &created, const J &op, bool revolve,
                                  const J *axis_report) {
    J probe = {{"thin_side", op.value("thin_side", std::string("both"))},
               {"thickness_mm", op["thin"].is_number() ? J(op["thin"].get<double>()) : J(nullptr)},
               {"surface_count", 0},
               {"feature_bbox_mm", nullptr}};
    auto units = inspect_length_units(board);
    auto scale_info = length_scale_to_mm(board, units);
    const double scale = (scale_info.known && scale_info.scale > 0.0) ? scale_info.scale : 1.0;

    bool has_axis = false;
    double ax_o[3] = {0.0, 0.0, 0.0};
    double ax_d[3] = {0.0, 0.0, 1.0};
    if (revolve && axis_report && axis_report->value("geometry_known", false) &&
        axis_report->contains("origin") && axis_report->at("origin").is_array() &&
        axis_report->at("origin").size() == 3 && axis_report->contains("direction") &&
        axis_report->at("direction").is_array() && axis_report->at("direction").size() == 3) {
        for (int i = 0; i < 3; ++i) {
            ax_o[i] = axis_report->at("origin")[i].get<double>() * scale;
            ax_d[i] = axis_report->at("direction")[i].get<double>();
        }
        double dlen = std::sqrt(ax_d[0] * ax_d[0] + ax_d[1] * ax_d[1] + ax_d[2] * ax_d[2]);
        if (dlen > 1e-12) {
            for (int i = 0; i < 3; ++i)
                ax_d[i] /= dlen;
            has_axis = true;
        }
    }

    J srf_ids = J::array();
    if (ProFeatureGeomitemVisit(&created, PRO_SURFACE, collect_geom_ids, nullptr, &srf_ids) !=
        PRO_TK_NO_ERROR)
        return probe;

    bool have_box = false;
    double bmin[3] = {0.0, 0.0, 0.0};
    double bmax[3] = {0.0, 0.0, 0.0};
    bool have_rad = false;
    double r_min = 0.0, r_max = 0.0, a_min = 0.0, a_max = 0.0;
    int srf_count = 0;

    for (const J &entry : srf_ids) {
        if (!entry.is_object() || !entry.contains("id") || !entry["id"].is_number_integer())
            continue;
        ProGeomitem gi = {};
        if (ProModelitemInit(board, entry["id"].get<int>(), PRO_SURFACE, &gi) != PRO_TK_NO_ERROR)
            continue;
        ProSurface srf = nullptr;
        if (ProGeomitemToSurface(&gi, &srf) != PRO_TK_NO_ERROR || !srf)
            continue;
        ProGeomitemdata *data = nullptr;
        if (ProSurfaceDataGet(srf, &data) != PRO_TK_NO_ERROR || !data ||
            !data->data.p_surface_data) {
            if (data)
                ProGeomitemdataFree(&data);
            continue;
        }
        ++srf_count;
        auto *p = data->data.p_surface_data;
        for (int i = 0; i < 3; ++i) {
            double lo = p->xyz_min[i] * scale;
            double hi = p->xyz_max[i] * scale;
            if (!have_box) {
                bmin[i] = lo;
                bmax[i] = hi;
            } else {
                bmin[i] = std::min(bmin[i], lo);
                bmax[i] = std::max(bmax[i], hi);
            }
        }
        have_box = true;
        ProGeomitemdataFree(&data);
    }

    if (has_axis) {
        J edge_ids = J::array();
        if (ProFeatureGeomitemVisit(&created, PRO_EDGE, collect_geom_ids, nullptr, &edge_ids) ==
            PRO_TK_NO_ERROR) {
            for (const J &entry : edge_ids) {
                if (!entry.is_object() || !entry.contains("id") || !entry["id"].is_number_integer())
                    continue;
                ProGeomitem gi = {};
                if (ProModelitemInit(board, entry["id"].get<int>(), PRO_EDGE, &gi) !=
                    PRO_TK_NO_ERROR)
                    continue;
                ProEdge edge = nullptr;
                if (ProGeomitemToEdge(&gi, &edge) != PRO_TK_NO_ERROR || !edge)
                    continue;
                for (int k = 0; k <= 4; ++k) {
                    ProVector xyz_pt = {};
                    if (ProEdgeXyzdataEval(edge, k * 0.25, xyz_pt, nullptr, nullptr, nullptr) !=
                        PRO_TK_NO_ERROR)
                        continue;
                    double dx = xyz_pt[0] * scale - ax_o[0];
                    double dy = xyz_pt[1] * scale - ax_o[1];
                    double dz = xyz_pt[2] * scale - ax_o[2];
                    double axial = dx * ax_d[0] + dy * ax_d[1] + dz * ax_d[2];
                    double rx = dx - axial * ax_d[0];
                    double ry = dy - axial * ax_d[1];
                    double rz = dz - axial * ax_d[2];
                    double rad = std::sqrt(rx * rx + ry * ry + rz * rz);
                    if (!have_rad) {
                        r_min = r_max = rad;
                        a_min = a_max = axial;
                        have_rad = true;
                    } else {
                        r_min = std::min(r_min, rad);
                        r_max = std::max(r_max, rad);
                        a_min = std::min(a_min, axial);
                        a_max = std::max(a_max, axial);
                    }
                }
            }
        }
    }

    probe["surface_count"] = srf_count;
    if (have_box) {
        probe["feature_bbox_mm"] = J::array(
            {J::array({bmin[0], bmin[1], bmin[2]}), J::array({bmax[0], bmax[1], bmax[2]})});
    }
    if (have_rad) {
        probe["min_radius_mm"] = r_min;
        probe["max_radius_mm"] = r_max;
        probe["axial_min_mm"] = a_min;
        probe["axial_max_mm"] = a_max;
    }
    return probe;
}

J extrude_or_revolve(const J &op, bool revolve) {
    if (revolve)
        validate_revolve_axis(op);
    ProFeature sketch_f = feature(op.at("sketch"));
    const bool sketch_points_axis = revolve && op.contains("axis") && op["axis"].is_object() &&
                                    op["axis"].value("kind", "") == "sketch_points";
    double sketch_points_axis_drift_mm = 0.0;
    if (sketch_points_axis)
        sketch_points_axis_drift_mm = ensure_revolve_sketch_centerline(op, sketch_f);
    bool cut = op.value("mode", "add") == "cut";
    double before_volume = 0.0;
    if (cut) {
        ProMassProperty mp_before = {};
        ProError mp_code = ProSolidMassPropertyWithDensityGet(
            (ProSolid)board, nullptr, PRO_MP_DENS_USE_ALWAYS, 1.0, &mp_before);
        if (mp_code != PRO_TK_NO_ERROR || !std::isfinite(mp_before.volume) ||
            mp_before.volume <= 0.0) {
            throw std::runtime_error(
                "Solid geometry degeneracy before cut: ProSolidMassPropertyWithDensityGet failed "
                "(code=" +
                std::to_string((int)mp_code) +
                "); solid topology is likely corrupted by an upstream large-radius round or "
                "self-overlapping feature rather than an empty cut.");
        }
        before_volume = mp_before.volume;
        log("volume_mm3=%.12f\n", before_volume);
    }
    // B4/F08: the non-target comparison needs the state before the feature
    // exists; captured only for a scoped cut so unscoped plans pay nothing.
    J bodies_before = cut && op.contains("scope") ? body_fingerprints() : J(nullptr);
    const bool check_add_material_side = !revolve && op.value("mode", "add") == "add" &&
                                         !op.value("new_body", false) &&
                                         !op.value("into_material", false) &&
                                         (op.value("direction", "positive") == "positive" ||
                                          op.value("direction", "positive") == "negative");
    bool add_mat_available = false;
    double add_mat_lo = 0.0, add_mat_hi = 0.0;
    if (check_add_material_side && op["sketch"].is_string()) {
        if (const J *entry = alias_entry(op["sketch"].get<std::string>());
            entry && entry->is_object() && entry->contains("origin") && entry->contains("normal")) {
            ProError code = PRO_TK_NO_ERROR;
            add_mat_available = material_interval_along_normal(
                vec((*entry)["origin"]), vec((*entry)["normal"]), add_mat_lo, add_mat_hi, code);
        }
    }
    ProSelection s = selection(sketch_f.id, PRO_FEATURE);
    std::string mode = op.value("mode", "add"), direction = op.value("direction", "positive");
    ProElement root = node(nullptr, PRO_E_FEATURE_TREE);
    integer(root, PRO_E_FEATURE_TYPE,
            mode == "cut"       ? PRO_FEAT_CUT
            : mode == "surface" ? PRO_FEAT_DATUM_SURF
                                : PRO_FEAT_PROTRUSION);
    integer(root, PRO_E_FEATURE_FORM, revolve ? PRO_REVOLVE : PRO_EXTRUDE);
    integer(root, PRO_E_EXT_SURF_CUT_SOLID_TYPE,
            mode == "surface" ? PRO_EXT_FEAT_TYPE_SURFACE : PRO_EXT_FEAT_TYPE_SOLID);
    integer(root, PRO_E_REMOVE_MATERIAL,
            mode == "cut" ? PRO_EXT_MATERIAL_REMOVE : PRO_EXT_MATERIAL_ADD);
    text(root, PRO_E_STD_FEATURE_NAME, wide(op.at("label")).c_str());
    ref(node(root, PRO_E_STD_SECTION), PRO_E_SEC_USE_SKETCH, s);
    ProSelectionFree(&s);
    if (mode != "surface")
        body_options(root, op);
    int sign = 1;
    if (op["sketch"].is_string()) {
        if (const J *entry = alias_entry(op["sketch"].get<std::string>()))
            sign = entry->value("section_normal_sign", 1);
    }
    if (direction == "negative")
        sign = -sign;
    std::string applied_direction = direction;
    J cut_direction = nullptr;
    if (!revolve && (cut || mode == "add") && op.value("into_material", false)) {
        const J *entry =
            op["sketch"].is_string() ? alias_entry(op["sketch"].get<std::string>()) : nullptr;
        auto frame_vector = [](const J &value) {
            return value.is_array() && value.size() == 3 && value[0].is_number() &&
                   value[1].is_number() && value[2].is_number();
        };
        if (!entry || !entry->is_object() || !entry->contains("origin") ||
            !entry->contains("normal") || !frame_vector((*entry)["origin"]) ||
            !frame_vector((*entry)["normal"]))
            throw std::runtime_error("INTO_MATERIAL_FRAME_UNAVAILABLE: into_material needs a "
                                     "sketch label whose alias "
                                     "records the sketch origin and normal; use an MCP-created "
                                     "sketch or set direction "
                                     "explicitly");
        const V origin = vec((*entry)["origin"]), normal = vec((*entry)["normal"]);
        double lo = 0.0, hi = 0.0;
        ProError outline_code = PRO_TK_NO_ERROR;
        if (!material_interval_along_normal(origin, normal, lo, hi, outline_code))
            throw std::runtime_error(
                "INTO_MATERIAL_SOLID_UNAVAILABLE: the existing solid could not be measured "
                "along "
                "the sketch normal (query code " +
                std::to_string((int)outline_code) +
                "); set direction explicitly before the first solid exists");
        // Material wholly on one side picks that side. A plane inside or through
        // the box picks the side with more material; equal extents keep positive.
        const double tolerance = 1e-6;
        int want = 0;
        if (hi <= tolerance)
            want = -1;
        else if (lo >= -tolerance)
            want = 1;
        else
            want = (-lo >= hi) ? -1 : 1;
        const int normal_sign = entry->value("section_normal_sign", 1);
        sign = normal_sign * want;
        applied_direction = want > 0 ? "positive" : "negative";
        cut_direction = {{"requested_direction", direction},
                         {"applied_direction", applied_direction},
                         {"method", "regeneration_outline_along_sketch_normal"},
                         {"material_interval_mm", {{"min", lo}, {"max", hi}}},
                         {"query_code", (int)outline_code},
                         {"basis", "conservative_orientation_box"}};
        char material_line[256];
        std::snprintf(material_line, sizeof(material_line),
                      "INTO_MATERIAL interval=[%.6f,%.6f] applied=%s\n", lo, hi,
                      applied_direction.c_str());
        log(material_line);
    }
    log("DIRECTION_SIGN=%d\n", sign);
    integer(root, PRO_E_STD_DIRECTION, sign > 0 ? 1 : -1);
    if (op.contains("thin")) {
        integer(root, PRO_E_FEAT_FORM_IS_THIN,
                revolve ? PRO_REV_FEAT_FORM_THIN : PRO_EXT_FEAT_FORM_THIN);
        real(root, PRO_E_THICKNESS, op["thin"]);
        std::string thin_side = op.value("thin_side", std::string("both"));
        int side_val = revolve ? PRO_REV_MATERIAL_BOTH_SIDES : PRO_EXT_MATERIAL_BOTH_SIDES;
        if (thin_side == "side_one")
            side_val = revolve ? PRO_REV_MATERIAL_SIDE_ONE : PRO_EXT_MATERIAL_SIDE_ONE;
        else if (thin_side == "side_two")
            side_val = revolve ? PRO_REV_MATERIAL_SIDE_TWO : PRO_EXT_MATERIAL_SIDE_TWO;
        integer(root, PRO_E_STD_MATRLSIDE, side_val);
    } else if (!revolve && cut) {
        // ProExtrude.h Table 4.2 marks PRO_E_STD_MATRLSIDE mandatory for Solid Cut
        // alongside PRO_E_FEAT_FORM_IS_THIN = PRO_EXT_FEAT_FORM_NO_THIN.
        // FEAT-156: cut_side='outside' (keep='inside') uses PRO_EXT_MATERIAL_SIDE_ONE
        // to remove material outside the closed contour instead of inside.
        const std::string cut_side = op.value("cut_side", std::string("inside"));
        integer(root, PRO_E_FEAT_FORM_IS_THIN, PRO_EXT_FEAT_FORM_NO_THIN);
        integer(root, PRO_E_STD_MATRLSIDE,
                cut_side == "outside" ? PRO_EXT_MATERIAL_SIDE_ONE : PRO_EXT_MATERIAL_SIDE_TWO);
    }
    // FEAT-008/T09B: keep the resolved axis identity for the result report.
    int revolve_axis_id = -1;
    ProError revolve_axis_code = PRO_TK_NO_ERROR;
    if (revolve) {
        if (op.contains("axis") && !sketch_points_axis) {
            integer(root, PRO_E_REVOLVE_AXIS_OPT, PRO_REV_AXIS_EXT_REF);
            ProSelection a = resolve(op["axis"]);
            ProModelitem axis_item = {};
            revolve_axis_code = ProSelectionModelitemGet(a, &axis_item);
            if (!revolve_axis_code && axis_item.type == PRO_AXIS)
                revolve_axis_id = axis_item.id;
            ref(root, PRO_E_REVOLVE_AXIS, a);
            ProSelectionFree(&a);
            // DEV-093 T4: stage the measured axis/plane relation before the
            // kernel sees the feature, so a regeneration refusal still carries
            // the numbers in its operation record.
            J staged = has_staged_operation_result ? staged_operation_result : J::object();
            staged["revolve_axis_plane_relation"] =
                revolve_axis_plane_relation(op, revolve_axis_id, revolve_axis_code);
            stage_operation_result(staged);
        } else {
            // BUG-233: precheck that an MCP-created sketch actually contains a
            // user construction centerline when revolve omits an explicit axis,
            // avoiding opaque ProFeatureWithoptionsCreate=-1 ("cause is not determined").
            if (!sketch_points_axis && op["sketch"].is_string()) {
                const J *sketch_meta = alias_entry(op["sketch"].get<std::string>());
                if (sketch_meta && sketch_meta->contains("geometry") &&
                    sketch_meta->at("geometry").is_array()) {
                    int drawn_centerlines = 0;
                    for (const J &e : sketch_meta->at("geometry")) {
                        if (e.is_object() && e.value("type", "") == "centerline")
                            ++drawn_centerlines;
                    }
                    if (sketch_meta->contains("revolve_centerline_id") &&
                        sketch_meta->at("revolve_centerline_id").is_number_integer())
                        ++drawn_centerlines;
                    if (drawn_centerlines == 0) {
                        ProElementFree(&root);
                        throw std::runtime_error(
                            "REVOLVE_AXIS_MISSING: revolve without an explicit axis requires a "
                            "construction centerline in sketch '" +
                            op["sketch"].get<std::string>() +
                            "' (found 0 user centerlines). Add a {\"type\":\"centerline\",...} "
                            "entity to the sketch or pass an explicit axis (e.g. "
                            "{\"kind\":\"sketch_points\",\"points\":[[u1,v1],[u2,v2]]} or a "
                            "datum axis).");
                    }
                }
            }
            integer(root, PRO_E_REVOLVE_AXIS_OPT, PRO_REV_AXIS_INT_REF);
        }
        ProElement angles = node(root, PRO_E_REV_ANGLE), from = node(angles, PRO_E_REV_ANGLE_FROM),
                   to = node(angles, PRO_E_REV_ANGLE_TO);
        integer(from, PRO_E_REV_ANGLE_FROM_TYPE, PRO_REV_ANG_FROM_NONE);
        integer(to, PRO_E_REV_ANGLE_TO_TYPE,
                direction == "symmetric" ? PRO_REV_ANG_SYMMETRIC : PRO_REV_ANG_TO_ANGLE);
        real(to, PRO_E_REV_ANGLE_TO_VAL, op.value("angle", 360.0));
    } else {
        ProElement dep = node(root, PRO_E_STD_EXT_DEPTH), from = node(dep, PRO_E_EXT_DEPTH_FROM),
                   to = node(dep, PRO_E_EXT_DEPTH_TO);
        std::string depth_type_str = op.value("depth_type", "blind");
        bool through_all = depth_type_str == "through_all";
        bool to_next = depth_type_str == "to_next";
        bool to_surface = depth_type_str == "to_surface";
        std::string depth2_type_str = (!through_all && direction != "symmetric" &&
                                       op.contains("depth2_type") && op["depth2_type"].is_string())
                                          ? op["depth2_type"].get<std::string>()
                                          : "";
        bool depth2_to_next = depth2_type_str == "to_next";
        bool depth2_to_surface = depth2_type_str == "to_surface";
        bool has_depth2 = !through_all && !depth2_to_next && !depth2_to_surface &&
                          direction != "symmetric" && op.contains("depth2") &&
                          op["depth2"].is_number();
        // A symmetric through-all cut must pierce both directions; TO_ALL with
        // FROM_NONE only removes material on one side (measured as half the
        // expected volume in the T05 acceptance matrix).
        integer(from, PRO_E_EXT_DEPTH_FROM_TYPE,
                through_all && direction == "symmetric" ? PRO_EXT_DEPTH_FROM_ALL
                : depth2_to_next                        ? PRO_EXT_DEPTH_FROM_NEXT
                : depth2_to_surface                     ? PRO_EXT_DEPTH_FROM_REF
                : has_depth2                            ? PRO_EXT_DEPTH_FROM_BLIND
                                                        : PRO_EXT_DEPTH_FROM_NONE);
        if (has_depth2)
            real(from, PRO_E_EXT_DEPTH_FROM_VALUE, op["depth2"].get<double>());
        else if (depth2_to_surface) {
            ProSelection sel = resolve(op.at("depth2_surface_ref"));
            ref(from, PRO_E_EXT_DEPTH_FROM_REF, sel);
            ProSelectionFree(&sel);
        }
        integer(to, PRO_E_EXT_DEPTH_TO_TYPE,
                through_all                ? PRO_EXT_DEPTH_TO_ALL
                : to_next                  ? PRO_EXT_DEPTH_TO_NEXT
                : to_surface               ? PRO_EXT_DEPTH_TO_REF
                : direction == "symmetric" ? PRO_EXT_DEPTH_SYMMETRIC
                                           : PRO_EXT_DEPTH_TO_BLIND);
        if (to_surface) {
            ProSelection sel = resolve(op.at("to_surface_ref"));
            ref(to, PRO_E_EXT_DEPTH_TO_REF, sel);
            ProSelectionFree(&sel);
        } else if (!through_all && !to_next)
            real(to, PRO_E_EXT_DEPTH_TO_VALUE, op.value("depth", 1.0));
        if (!through_all && op.contains("draft_angle") && op["draft_angle"].is_number()) {
            double draft_deg = op["draft_angle"].get<double>();
            ProElement drft = node(root, PRO_E_EXT_COMP_DRFT_ANG);
            integer(drft, PRO_E_EXT_DRFT_ANG, PRO_EXT_DRFT_ANG_DRAFT);
            real(drft, PRO_E_EXT_DRFT_ANG_VAL, draft_deg);
        }
    }
    auto capture_failed_section = [&]() {
        J section = {{"available", false}};
        ProSection saved = nullptr;
        ProError copy_code = ProFeatureSectionCopy(&sketch_f, 0, &saved);
        if (!copy_code) {
            section = section_profile_summary(saved, "feature_create_failure");
            ProSectionFree(&saved);
        } else
            section["query_code"] = copy_code;
        J staged = has_staged_operation_result ? staged_operation_result : J::object();
        staged["native_section"] = section;
        stage_operation_result(staged);
        return section;
    };
    ProFeature f = {};
    try {
        f = create(root);
    } catch (ProError error) {
        ProElementFree(&root);
        if (last_toolkit_error != "ProFeatureWithoptionsCreate")
            throw;
        J section = capture_failed_section();
        throw std::runtime_error(section_create_failure(op, revolve, error, section));
    } catch (const std::runtime_error &err) {
        ProElementFree(&root);
        J section = capture_failed_section();
        if (section.value("available", false) && section.value("open_ends", 0) > 0) {
            throw std::runtime_error(std::string(err.what()) + ". " +
                                     section_create_failure(op, revolve, PRO_TK_NO_ERROR, section));
        }
        throw;
    }
    CK(ProElementFree(&root));
    ProFeatStatus created_status = PRO_FEAT_ACTIVE;
    {
        if (ProFeatureStatusGet(&f, &created_status) == PRO_TK_NO_ERROR &&
            created_status != PRO_FEAT_ACTIVE) {
            log("CREATED_FEATURE_STATUS=%d feature_id=%d\n", (int)created_status, f.id);
            J section = capture_failed_section();
            if (section.value("available", false) && section.value("open_ends", 0) > 0)
                throw std::runtime_error(
                    section_create_failure(op, revolve, PRO_TK_GENERAL_ERROR, section));
        }
    }
    if (!revolve) {
        // FEAT-158 (P2-3): persist extrude recipe on the alias so a later mirror
        // operation (even in a subsequent job or across an arbitrary datum plane)
        // can replay the exact reflected sketch + extrude natively.
        J extrude_spec = {{"op", "extrude"}};
        for (const char *ek :
             {"sketch", "mode", "depth_type", "depth", "depth2_type", "depth2", "direction",
              "cut_side", "thin", "thin_side", "draft_angle", "new_body"}) {
            if (op.contains(ek) && !op[ek].is_null())
                extrude_spec[ek] = op[ek];
        }
        J extra = {{"extrude_spec", std::move(extrude_spec)}};
        if (mode == "surface") {
            J qids = J::array();
            if (ProFeatureGeomitemVisit(&f, PRO_QUILT, collect_geom_ids, nullptr, &qids) ==
                    PRO_TK_NO_ERROR &&
                qids.size() == 1 && qids[0]["id"].is_number_integer()) {
                extra["quilt_id"] = qids[0]["id"];
                extra["result_quilt_id"] = qids[0]["id"];
            }
        }
        remember(op, f, std::move(extra));
    } else {
        // FEAT-192: persist revolve recipe on the alias so a later mirror
        // operation can replay the reflected sketch + revolve across any datum plane.
        J revolve_spec = {{"op", "revolve"}};
        for (const char *rk : {"sketch", "mode", "angle", "angle2", "direction", "cut_side", "thin",
                               "thin_side", "new_body"}) {
            if (op.contains(rk) && !op[rk].is_null())
                revolve_spec[rk] = op[rk];
        }
        remember(op, f, {{"revolve_spec", std::move(revolve_spec)}});
    }
    J details = {{"feature_id", f.id}};
    if (!revolve && mode == "surface") {
        if (const J *entry = alias_entry(op.at("label").get<std::string>())) {
            if (entry->is_object() && entry->contains("quilt_id"))
                details["quilt_id"] = (*entry)["quilt_id"];
        }
    }
    J fext = feature_extent_mm_report(&f);
    if (!fext.is_null())
        details["feature_extent_mm"] = fext;
    if (op.value("new_body", false)) {
        try {
            int created_bid = resolve_body_label_to_id(op.at("label").get<std::string>());
            details["body_id"] = created_bid;
            details["body_label"] = op.at("label");
        } catch (...) {
        }
    }
    if (!cut_direction.is_null()) {
        details["extrude_direction"] = cut_direction;
        if (cut)
            details["cut_direction"] = cut_direction;
    }
    if (check_add_material_side && add_mat_available) {
        constexpr double gap_eps = 1e-3;
        const bool away_pos = (direction == "positive" && add_mat_hi < -gap_eps);
        const bool away_neg = (direction == "negative" && add_mat_lo > gap_eps);
        if (away_pos || away_neg) {
            details["direction_may_be_flipped"] = true;
            details["material_side_warning"] = {
                {"reason", "add_extruded_away_from_existing_solid"},
                {"requested_direction", direction},
                {"material_interval_mm", {{"min", add_mat_lo}, {"max", add_mat_hi}}},
                {"suggested_direction", away_pos ? "negative" : "positive"},
                {"hint", "The existing solid lies strictly on the opposite side of the sketch "
                         "plane with a gap; if this add extruded away from the solid by mistake, "
                         "reverse direction or retry with into_material=true."},
            };
        }
    }
    const bool is_thin = op.contains("thin") && !op["thin"].is_null();
    if (is_thin)
        details["thin_side"] = op.value("thin_side", std::string("both"));
    if (revolve) {
        details["revolve_axis"] =
            revolve_axis_report(op, f, sketch_f, revolve_axis_id, revolve_axis_code);
        if (sketch_points_axis)
            details["sketch_points_axis_drift_mm"] = sketch_points_axis_drift_mm;
        if (op.contains("angle_clamped_from_deg") && op["angle_clamped_from_deg"].is_number())
            details["angle_clamped_from_deg"] = op["angle_clamped_from_deg"];
    } else
        details["extrude_depth"] = extrude_depth_report(f, op);
    if (is_thin) {
        const J *ax_ptr =
            (revolve && details.contains("revolve_axis")) ? &details["revolve_axis"] : nullptr;
        details["material_side_probe"] = thin_material_side_probe(f, op, revolve, ax_ptr);
    }
    if (!revolve && op.contains("scope")) {
        std::vector<int> resolved_scope_ids = scope_body_ids(op);
        details["scope_applied"] = scope_applied_report(op, f, bodies_before, resolved_scope_ids);
        const J &applied = details["scope_applied"];
        // The receipt is evidence, not a formality: a scope the created feature
        // does not carry (unreadable element, "all bodies", or a different id)
        // must fail instead of reporting success for geometry it never scoped.
        auto sorted_ids = [](const J &arr) -> std::vector<int> {
            std::vector<int> v;
            if (arr.is_array()) {
                for (const auto &x : arr)
                    if (x.is_number_integer())
                        v.push_back(x.get<int>());
            }
            std::sort(v.begin(), v.end());
            return v;
        };
        std::vector<int> expected_sorted = resolved_scope_ids;
        std::sort(expected_sorted.begin(), expected_sorted.end());
        bool resolved = applied["query_code"] == PRO_TK_NO_ERROR &&
                        applied["applied_body_ids"].is_array() &&
                        sorted_ids(applied["applied_body_ids"]) == expected_sorted;
        if (!resolved) {
            J staged = has_staged_operation_result ? staged_operation_result : J::object();
            staged["scope_applied"] = applied;
            stage_operation_result(staged);
            throw std::runtime_error(
                "F08_SCOPE_RESOLVE_FAILED: the created feature does not carry the requested "
                "scope.body_ids; see scope_applied in the operation result and "
                "creo_capabilities known_limitations.cut_scope");
        }
        const J &unchanged = applied["non_target_bodies_unchanged"];
        if (unchanged.is_boolean() && !unchanged.get<bool>()) {
            J staged = has_staged_operation_result ? staged_operation_result : J::object();
            staged["scope_applied"] = applied;
            stage_operation_result(staged);
            throw std::runtime_error(
                "F08_SCOPE_NON_TARGET_CHANGED: a body outside scope.body_ids changed; the cut "
                "touched geometry it was told to leave alone");
        }
    }
    if (cut) {
        CK(ProSolidRegenerate((ProSolid)board, PRO_REGEN_NO_FLAGS));
        ProMassProperty mp_after = {};
        ProError mp_after_code = ProSolidMassPropertyWithDensityGet(
            (ProSolid)board, nullptr, PRO_MP_DENS_USE_ALWAYS, 1.0, &mp_after);
        if (mp_after_code != PRO_TK_NO_ERROR || !std::isfinite(mp_after.volume) ||
            mp_after.volume < 0.0) {
            throw std::runtime_error(
                "Solid geometry degeneracy after cut: ProSolidMassPropertyWithDensityGet failed "
                "(code=" +
                std::to_string((int)mp_after_code) +
                "); the cut intersected degenerate/self-overlapping solid geometry (check "
                "upstream large-radius rounds or boolean features) rather than removing zero "
                "material.");
        }
        double after_volume = mp_after.volume;
        log("volume_mm3=%.12f\n", after_volume);
        double removed = before_volume - after_volume;
        log("CUT_MATERIAL_REMOVED_MM3=%.12f\n", removed);
        double threshold = std::max(1e-9, fabs(before_volume) * 1e-12);
        if (removed <= threshold) {
            ProFeatStatus post_status = created_status;
            ProFeatureStatusGet(&f, &post_status);
            J depth_report = revolve ? J::object() : details["extrude_depth"];
            J context =
                cut_geometry_context(op, revolve, sign, before_volume, after_volume, removed,
                                     threshold, depth_report, sketch_f, applied_direction);
            context["created_feature_status"] = (int)post_status;
            context["feature_regeneration_failed"] = (post_status != PRO_FEAT_ACTIVE);
            if (!fext.is_null())
                context["feature_extent_mm"] = fext;
            if (post_status == PRO_FEAT_ACTIVE && context.contains("material_interval_mm") &&
                context["material_interval_mm"].is_object() &&
                context["material_interval_mm"].value("available", false)) {
                const bool side_has_mat =
                    sign > 0
                        ? context["material_interval_mm"].value("positive_side_has_material", false)
                        : context["material_interval_mm"].value("negative_side_has_material",
                                                                false);
                if (side_has_mat && !fext.is_null())
                    context["possible_geometry_degeneracy"] = true;
            }
            if (!revolve) {
                ProElement cut_tree = nullptr;
                if (ProFeatureElemtreeExtract(&f, nullptr, PRO_FEAT_EXTRACT_NO_OPTS, &cut_tree) ==
                        PRO_TK_NO_ERROR &&
                    cut_tree) {
                    J tree_rb = J::object();
                    ProElement dir_elem = get(cut_tree, {PRO_E_STD_DIRECTION});
                    int dir_val = 0;
                    if (dir_elem &&
                        ProElementIntegerGet(dir_elem, nullptr, &dir_val) == PRO_TK_NO_ERROR)
                        tree_rb["pro_e_std_direction"] = dir_val;
                    ProElement ms_elem = get(cut_tree, {PRO_E_STD_MATRLSIDE});
                    int ms_val = 0;
                    if (ms_elem &&
                        ProElementIntegerGet(ms_elem, nullptr, &ms_val) == PRO_TK_NO_ERROR)
                        tree_rb["pro_e_std_matrlside"] = ms_val;
                    if (!tree_rb.empty())
                        context["extrude_tree_readback"] = std::move(tree_rb);
                    ProFeatureElemtreeFree(&f, cut_tree);
                }
            }
            J staged = has_staged_operation_result ? staged_operation_result : J::object();
            staged["cut_geometry_context"] = context;
            stage_operation_result(staged);
            throw std::runtime_error(cut_no_material_failure(revolve, context));
        }
        details["material_removed_mm3"] = removed;
        // FEAT-163 (B1): publish the swept cut interval along the sketch normal on
        // successful blind/symmetric extrude cuts so layered parts with identical dV
        // on both sides can be verified directly from the receipt.
        if (!revolve && op["sketch"].is_string()) {
            const J *sk_entry = alias_entry(op["sketch"].get<std::string>());
            const J &edepth = details["extrude_depth"];
            if (sk_entry && sk_entry->is_object() && sk_entry->contains("origin") &&
                sk_entry->contains("normal") && edepth.is_object() &&
                edepth.value("effective_depth_mm", J(nullptr)).is_number()) {
                const double eff_d = edepth["effective_depth_mm"].get<double>();
                const std::string eff_t = edepth.value("effective_depth_type", std::string(""));
                if (eff_d > 0.0 && eff_t != "through_all") {
                    const bool is_sym = (eff_t == "symmetric");
                    const double s_off = is_sym ? -eff_d / 2.0 : 0.0;
                    const double e_off = is_sym ? eff_d / 2.0 : eff_d;
                    const V sk_o = vec((*sk_entry)["origin"]);
                    const V sk_n = vec((*sk_entry)["normal"]);
                    const V ax = scale(sk_n, (double)sign);
                    details["cut_interval_mm"] = {
                        {"available", true},
                        {"direction", applied_direction},
                        {"direction_sign", sign},
                        {"normal", (*sk_entry)["normal"]},
                        {"axis", ax},
                        {"start_offset_mm", s_off},
                        {"end_offset_mm", e_off},
                        {"start_point_mm", add(sk_o, scale(ax, s_off))},
                        {"end_point_mm", add(sk_o, scale(ax, e_off))},
                        {"effective_depth_mm", eff_d},
                        {"effective_depth_type", eff_t},
                    };
                }
            }
        }
        if (!revolve && !is_thin) {
            const std::string req_cut_side = op.value("cut_side", std::string("inside"));
            details["cut_side"] = req_cut_side;
            ProElement cut_tree = nullptr;
            if (ProFeatureElemtreeExtract(&f, nullptr, PRO_FEAT_EXTRACT_NO_OPTS, &cut_tree) ==
                    PRO_TK_NO_ERROR &&
                cut_tree) {
                ProElement ms_elem = get(cut_tree, {PRO_E_STD_MATRLSIDE});
                int ms_val = -1;
                if (ms_elem && ProElementIntegerGet(ms_elem, nullptr, &ms_val) == PRO_TK_NO_ERROR) {
                    details["material_side_readback"] = {
                        {"pro_e_std_matrlside", ms_val},
                        {"applied_cut_side",
                         ms_val == PRO_EXT_MATERIAL_SIDE_ONE
                             ? "outside"
                             : (ms_val == PRO_EXT_MATERIAL_SIDE_TWO ? "inside" : "other")},
                        {"matches_request",
                         (req_cut_side == "outside" && ms_val == PRO_EXT_MATERIAL_SIDE_ONE) ||
                             (req_cut_side == "inside" && ms_val == PRO_EXT_MATERIAL_SIDE_TWO)},
                    };
                }
                ProFeatureElemtreeFree(&f, cut_tree);
            }
        }
        ProSection cut_sec = nullptr;
        if (ProFeatureSectionCopy(&sketch_f, 0, &cut_sec) == PRO_TK_NO_ERROR) {
            J sec_summary;
            try {
                sec_summary = section_profile_summary(cut_sec, "cut_success");
            } catch (...) {
                ProSectionFree(&cut_sec);
                throw;
            }
            CK(ProSectionFree(&cut_sec));
            details["solved_section_area_mm2"] =
                sec_summary.value("solved_section_area_mm2", J(nullptr));
            J compact_sec = J::object();
            for (const char *key : {"available", "b_spline_entities", "closed_contours",
                                    "open_ends", "solved_section_area_mm2"})
                if (sec_summary.contains(key))
                    compact_sec[key] = sec_summary[key];
            details["native_section"] = std::move(compact_sec);
        }
    }
    int active = active_body_count();
    if (active == 1 && !op.value("skip_empty_body_cleanup", false)) {
        // BUG-208: cleanup of an undeletable empty base body (sheetmetal
        // template) is skipped and disclosed instead of failing the feature.
        J cleanup = remove_empty_body();
        if (cleanup.contains("skipped") && cleanup["skipped"].is_array() &&
            !cleanup["skipped"].empty())
            details["empty_body_cleanup"] = cleanup;
    }
    return details;
}

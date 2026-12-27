# MCP_CREO_MechDog 0.128.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.127.0

## 本版亮点（`BUG-380`–`BUG-386` 运动眼镜 IR 直通与预览反馈修复）

本版公开工具维持 **130** 个，默认工具面维持 **`compact=20`**，内置种子 12 枚，内置工程配方 15 篇，CrossCAD Profile 保持 `1.2.0`（`crosscad-ir@v1.2.0`）与服务声明 **`"L2"`**，C1 自动编译节点维持 **35/38**（`trim_surface` 与 `mirror_body` 两项既有 C1 节点的可用子集扩大，不单边放宽 Layer 1 取值语义）。因修改原生预览 `native/preview.h` 与 `native/generic_dispatch.cpp`，**已重编 `creo_worker.exe`**。

1. **`BUG-380`：`trim_surface` L1/C1 契约统一与 NURBS `knots` 优先**
   - C1 白名单补 `surface_bodies`/`keep`；隐式目标只统计“未消耗且未被后续裁剪替代的存活曲面片”（排除草图、`thicken` 已消耗片与实体特征），候选 `types` 与 `source_ids` 一一对应。
   - 自由曲面目标与非竖直/闭合样条草图工具经 FEAT-241 草图帘面展开为原生 `surface_trim`（`tool.kind='sketch'`）直裁（告警 `TRIM_TOOL_AS_SKETCH_CURTAIN`）；严格 XY 竖直裁线 + 平面/fill 保留原 `datum_plane` 捷径。
   - `spline` 显式给 `control_points`+`knots` 时优先精确 `b_spline` 并推断 `degree`（同时带扁平 `points` 发 `NURBS_KNOTS_PREFERRED_OVER_POINTS` 而不静默改插值；节点数非法报 `GAP_INVALID_NURBS_KNOTS`）。L1 省略 `degree`/`order` 仍需扁平 `points` 过 L1（遵守 AG-01）。
2. **`BUG-381`：`mirror_body` 实体账本追踪与独立 `thicken` 确定性重放**
   - 静态实体账本引入别名追踪：`combine`/`boolean_bodies` 消费 `tool` 后将存活目标体与 cut 等特征标签并入存活别名集，以切除标签为 `main_body` 的 `combine` 产物可证明为唯一活动实体并降为整件 `mirror(kind='part')`。
   - 独立对称 `thicken`（`side='both'`、`merge_result=false`/`new_body=true`）且 `merge_solids=false` 时，改为镜像上游源曲面（`surface_sweep`/`surface_planar`/`surface_fill`）草图与截面并用原生 `sweep(mode='surface')`/`surface_fill` 重放镜像片，再镜像裁剪草图/`keep_near_point` 重裁并对称 `thicken(new_body=True)`，清理 `kept_quilt_id` 误导提示。单边/非独立源保持 Fail-Closed。
3. **`BUG-382`：`thicken` 单侧半厚/总壁厚口径统一**
   - IR `thicken` `side="both"` 的 `thickness`（m）是**单侧半厚 T**（总壁厚 `2T`），原生 `side="symmetric"` 的 `thickness`（mm）是**总壁厚**：`native_thicken_mm = ir_thickness_m * 1000.0 * (2.0 if side == "both" else 1.0)`。手册、配方与能力地图明确警示勿把单侧半厚当总壁厚或盲抄 `README_REBUILD.md` 模板措辞。
4. **`BUG-383`：建模手册两类 GAP 红线与 `crosscad-package/1` 原生阶段配方**
   - 明确区分“源数据/格式缺陷 GAP”与“C1 子集 GAP”，**严禁篡改节点几何、轮廓或拓扑去硬凑 C1**；改模/重放前先 `creo_execute_ir(dry_run=true)`。
   - 写清 `crosscad-package/1`（`manifest.json` / `README_REBUILD.md` / `parts/<key>.ir.json` / `parts/<key>.stages.json` `mechdog-native-stages/1`）优先走原生阶段串行：取 `stage["operations"]` 内联传 `creo_execute_plan(operations=...)` 逐阶段执行（`plan_file` 只收裸数组，直传 `.stages.json` 报 `PLAN_FILE_NOT_ARRAY`），最终 `verify_mode="final_reload"`。
   - 离线拒收回执加性输出 `native_stages_file`、`manifest_recommended_route`、`manifest_creo_ir_direct_supported` 与 `package_route_hint`（缺 `manifest` 字段时自动探测同目录 `.stages.json` 回退）。
5. **`BUG-384`：原生 `mirror` 手册全面勘误**
   - 清除 `mirror(scope="part")` 非法示例与 `kind='body'` 误导：整件镜像写 `references=[{"kind":"part"}]`，源特征回放写 `kind='feature'`；`datum_plane` 的 `plane.axis` 是**法向**（`x`→YZ、`y`→XZ、`z`→XY）。
6. **`BUG-385`：`combine` cut 标签误告警消除与 compact GAP 完整回执**
   - `inherited_body_labels` 识别 `mode!='add'` 切除/减料特征标签属于既有体继承别名，`main_body` 引用 `operation='cut'` 标签不再误报 `CROSSCAD_BODY_LABEL_NOT_INDEPENDENT` 或建议改 `merge_result=false`。
   - `creo_execute_ir(response_detail='compact')` 离线拒收在 GAP ≤ 8 时完整保留全部条目与 `message`/`node_id`（`total_gap_count`/`truncated_gap_count` 如实为 N/0），预算保护优先压缩 `hint`；`compatibility` 各 gap/error 项补齐 `message`。
7. **`BUG-386`：JPEG `fit='tight'` 实体紧包络取景与草图/曲线隐藏恢复**
   - `jpeg_options.fit_scope`（默认 `"solids"`，可选 `"all_geometry"`）：`solids` 下 `viewport_model_bbox_mm` 与紧包络按活动非构造实体紧包络计算（`viewport_model_bbox_basis="solid_tessellation"`），不再被辅助曲面/草图远端点拉偏。
   - 导出前临时隐藏草图/曲线特征 modelitem（`PRO_FEAT_CURVE`）及未隐藏的 `PRO_CURVE` geomitem，导出后精确恢复原可见状态（`restore_status="restored"`）。

## 门禁与实机证据摘要

- **Creo 10.0.0.0 实机 5/5 场景全部通过**（全部 `saved_file_reloaded_and_verified=true`，机器证据见本机忽略的 `build/live_bug380_386_evidence.json` 及发布记录表格）：
  - 场景 A（`trim_surface` + NURBS `knots` 帘面直裁 + `thicken`）：job `d1969aef62b743a79bf7797d832e6c2e`，保留面积 `1569.970 mm²`、对称加厚体积 `3139.928 mm³`。
  - 场景 B1（`combine` cut 别名整件镜像合并）：job `ab94d6959b2d489885c4d27d2f5cb62c`，体积精确 `3900.0 → 7800.0 mm³`，bbox 关于 YZ 对称。
  - 场景 B2（独立 `thicken` 镜像重放体积对比）：job `9e82eefe4e3644ecba43eca3433ac168`，左右镜片体积 `3139.932 vs 3139.932 mm³`（总 `6279.866 mm³`），`active_material_bodies=2`，bbox x∈[-31.125, 31.125]。
  - 场景 C（JPEG `fit_scope` 与显示隐藏恢复）：默认 `solids` 包络 min=[5,-10,0]/max=[35,10,4] 与实体紧包络一致，`restore_status='restored'`；第二次 `all_geometry` 再次从未隐藏状态隐藏证实第一次已恢复。
  - 场景 D（compact GAP 与包路由）：4 个 GAP `message` 完整保留且与 `compile_sw_graph` 逐字一致，`total_gap_count=4`/`truncated_gap_count=0`、`native_called=false`，`package_route_hint`/`native_stages_file` 齐备。
- **离线门禁**：`tools/dev_check.py`（风格基线零新增回归、`lint_findings=0`、`unformatted_files=0`、3 项离线验收）与 `tools/test_unit.py` 全量单测绑定报告见 [RELEASE-0.128.0.md](../validation/RELEASE-0.128.0.md) 与 [RELEASE-POSTCHECK-2026-11-07.md](../development/RELEASE-POSTCHECK-2026-11-07.md)。

## 升级提示、上游协同边界与未测范围

- 本版含原生 `preview.h` / `generic_dispatch.cpp` 改动，升级后须**重编 `creo_worker.exe`** 并在客户端**重连 MCP 服务**以加载新版 Python 与原生执行器。
- **上游 SW 导出包生成器协同项（不在本仓仓库边界，已移交上游跟踪）**：① 上游 `README_REBUILD.md` 模板把 `side='both'` 单侧值误写为“总壁厚”的模板措辞修正（BUG-382）；② 上游导出 `.ir.json` 时给 `trim_surface` 节点补写 `surface_bodies` 字段（BUG-380）；③ 上游导出 `manifest.json` 补写 `creo_ir_direct_supported`/`recommended_route` 字段（BUG-383）。本仓已在消费端自动解析/容错并在手册与回执中给出正确指引。
- **未测范围**：本机仅有 **Creo 10.0.0.0**，未在本机 Creo **12.4**（反馈原始环境）与 Creo **9**（无 SDK）实机复测，反馈环境的 12.4 实测结果待发布升级后确认；未重跑全量 56 场景公开 MCP 黑盒与 SolidWorks 2026 跨端消费端实机腿；`FEAT-257` 独立机器 B / SW 消费端复核仍开放；非 C1 子集（如 `hem`、单边 `side1`/`side2` `thicken` 镜像、非支持源片类型的 `mirror_body`）继续 Fail-Closed。

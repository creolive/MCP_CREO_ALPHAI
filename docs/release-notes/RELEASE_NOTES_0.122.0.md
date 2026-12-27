# MCP_CREO_MechDog 0.122.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.121.0

## 本版亮点（`FEAT-259`：PS5 第一梯队自由曲面与片体编辑原生能力及 CrossCAD Profile `1.2.0`）

本版包含 C++ 原生执行器扩展，**需要重编 `creo_worker.exe`**（本机验收构建 SHA256：`bfb77ebde1b01eb9d82a5edf11607f8045158cedc72c593461e85a982c390245`）；公开工具仍为 130 个，默认工具面维持 `compact=20`，内置种子 12 枚，内置工程配方 15 篇。

1. **新增原生自由曲面与片体编辑能力（`native/surface_extend.cpp`、`native/body_quilt_delete.cpp`）**：
   - **`surface_extend`（`PRO_FEAT_EXTEND=989`）**：经 Creo 10.0.0.0 `PRO_FEAT_CR_INCOMPLETE_FEAT` + `ProFeatureElemtreeExtract` 实测获取准确元素树（`PRO_E_STD_CURVE_COLLECTION_APPL` 位于根层）；支持 `quilt` + `edge_near=[x,y,z]`（内置 `face_references==1` 单侧边界边遍历器）、`all_boundary_edges=true` 或显式 `reference`/`edges`。仅开放 Creo 10 实测验证的 `"same"`（2，同曲率延伸）与 `"tangent"`（3，线性相切延伸）；`type=0`（再生 `status=6`）与 `type=1`（`create_code=-1`）保持 Fail-Closed。
   - **`delete_body`（`PRO_FEAT_REMOVEBODY=1307`）**：支持按 `body_label`、`body_id` 或 `bodies[]` 安全移除多实体零件中的指定活动体，保留其余实体与特征历史可再生。
   - **`delete_quilt`（`PRO_FEAT_RM_SURF=1243` + `PRO_SURFCOLL_QUILT_SRFS`）**：移除目标面组全部表面；回执准确区分 Creo 保留的 0 面空槽（`target_quilt_removed=true`、`target_quilt_after_face_count=0`、`after_non_empty_quilt_count`）。
2. **放宽 `extrude(mode="surface")` 与解除 `BUG-115` 同计划修剪链路限制**：
   - 依 `ProExtrude.h` 表 4.2 / 注 4 放开曲面拉伸 `draft_angle` 与 `depth2_type="blind"/"to_surface"`（`to_next` 维持实体专用），并验证 `start_offset` 协同工作。
   - 解除 `schema.py` 与 `crosscad/compiler.py` 的旧 `BUG-115` 同计划拦截；Creo 10 实机验证同计划 `surface_fill -> surface_trim -> surface_trim -> thicken` 稳定闭环（`1200 -> 900 -> 600 mm² -> 1200.0 mm³`）。
3. **`surface_boundary_fill` Creo 10 实机双路径探针固化（诚实 Fail-Closed）**：
   - Route A（`INCOMPLETE` + `ProFeatureElemtreeExtract`）：`create_code=0`（0 元素错误），`extract_code=-18`。
   - Route B（直建 `Probbl.h` 完整树，`TAN_COND_TYPE=0/1/2`）：`create_code=-2`（`PRO_TK_BAD_INPUTS`，因 `TAN_COND_FREE` 未在 Creo 10/13.4 SDK 定义）。
   - 继续在 `UNAVAILABLE_OPERATIONS` 门控并明确区分“免常驻回调 `surface_boundary_fill` 受内核阻塞”与“常驻回调 `surface_loft` 可用”。
4. **CrossCAD Exchange Profile `1.2.0`（`crosscad-ir/1.2`，向后兼容 `1.0.0` / `1.1.0`，纯 MIT 净室）**：
   - 词表扩至 **38** 节点，C1 自动编译扩至 **34/38**：新增 **`surface_cut`**（→`solidify(mode="cut")`）、**`var_fillet`**（→`round(variable_radii=...)`）、**级联 `trim_surface`**（回溯裁剪边界校验）及 `surface_extrude` 拔模透传。
5. **Creo 10.0.0.0 实机 7/7 闭环验收（`tools/live_tests/test_v0122_surface_tier1_live.py`，耗时 `41.15s`）**：
   - 全部写入场景满足 `saved_file_reloaded_and_verified=true`（含端到端复合自由曲面样件：`surface extrude(draft=5°) -> surface_extend(same=10mm) -> 级联 surface_trim #1 & #2 -> thicken(2mm) -> delete_quilt(辅助面组)`，最终体积 `1979.2034 mm³`，剩余非空面组 `1`）。

## 升级提示、门禁与未测范围

- **需重编原生执行器 `creo_worker.exe`**（更新后重启 MCP 服务自动检测并触发重编，或手动调用 `bridge.build_native()`）。
- 全量单元测试通过（以本版绑定的 `tools/test_unit.py` 报告与发布后回填为准）；`check_native_layout.py`、`dev_check.py`、`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py` 与 `check_worktree_clean.py` 均退出码 0，完整记录见 [RELEASE-0.122.0.md](../validation/RELEASE-0.122.0.md)。
- 未测范围：`surface_extend` 的近似模式（`type=0/1`）在 Creo 10 实测失败故未开放；`FEAT-257` 仍保留独立机器 B / SW 消费端跨端复核；本轮未执行 Creo 9 / 12.4 跨版本复测。

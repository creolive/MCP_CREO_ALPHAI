# 发布记录：MCP_CREO_MechDog 0.122.0

- **版本**：`0.122.0`（MINOR）- 上一版本：`0.121.0`（Tag `v0.121.0`，Commit `bdfbdc0f5c5e1eddf9c886752d1d393df6fefd54`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.122.0
- **远端核对状态**：已验证（GitHub Release `499002994`，非草稿、非 Pre-release；创建于 `2026-12-27T00:12:18Z`，发布于 `2026-12-27T00:12:38Z`；附注标签 `v0.122.0` 对象 `787a76671ab1d483a5dc0899cae82f277f0c7f69`，目标提交 `a44539ba4537d605b01e22429f515cf211b5eccb`；`tools/check_release_assets.py --tag v0.122.0` 退出码 0，输出 `v0.122.0: four assets downloaded and verified; both sidecars match; release body self-proof verified`）。
- **原生构建**：本版新增 `native/surface_extend.cpp`、`native/body_quilt_delete.cpp` 并修改 `generic_solid.cpp`/`surfaces.cpp`/`generic_api.h`/`generic_dispatch.cpp`，需重编 `creo_worker.exe`（本机验收构建 SHA256：`bfb77ebde1b01eb9d82a5edf11607f8045158cedc72c593461e85a982c390245`）。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.122.0-source.zip`（SHA256 `4fce616475e73c3cf4a55e3f06ae24783520a89a4bd35c1205698f1179d8daee`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.122.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- 种子库归档：`MCP_CREO_MechDog-0.122.0-seed-library.zip`（SHA256 `9d71216bae75effea33f21a00b7d9e9fb6a9e881bce2dad5acc7c74ff3627541`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.122.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| FEAT-259 | FEAT | 已关闭 | 0.122.0 | v0.122.0 | PS5 第一梯队自由曲面与片体编辑原生能力（`surface_extend`、`delete_body`、`delete_quilt`、`extrude(mode="surface")` 拔模与 `depth2_type="blind"/"to_surface"`、解除 `BUG-115` 同计划链路限制、`surface_boundary_fill` 双路径 Creo 10 探针边界固化）及 CrossCAD Profile `1.2.0`（38 词表、C1 34/38、级联 `trim_surface`、`surface_cut`、`var_fillet`）；Creo 10 实机 7/7 全通过（`41.15s`）。 |

## Creo 10 实机验收证据（`tools/live_tests/test_v0122_surface_tier1_live.py`，`41.15s`，7/7 通过）

| 场景 | 关键实测结果 | 重载校验 |
| --- | --- | --- |
| 1. `surface_extend` | R=20 四分之一圆柱（942.4778 mm²）：`same=2` → `1245.6941 mm²`（`+303.2163 mm²`）；`tangent=3` → `1242.4778 mm²`（`+300.0000 mm²`） | `true` |
| 2. `delete_body` | 双体实体 `2 → 1` 活动体，剩余体积 `1999.9999999999998 mm³` | `true` |
| 3. `delete_quilt` | 双面组 `2 → 1` 非空面组，目标面组 `face_count=0` / `area=0.0`，保留面组 `200.0 mm²` | `true` |
| 4. `surface_boundary_fill` 门控 | 预提交拒绝，附实机探针证据（Route A `extract=-18`、Route B `create=-2` `tc=0/1/2`） | N/A（门控拒绝） |
| 5. `extrude(mode="surface")` 拔模与 `start_offset`/`to_surface` | `draft_angle=10°` 扩口至 `1911.1580 mm²`（直壁 `1600.0 mm²`） | `true` |
| 6. CrossCAD C1 Profile `1.2.0` | 级联 `trim_surface → trim_surface → thicken` = `1200.0 mm³`；`surface_cut + var_fillet` = `11990.8174 mm³` | `true` |
| 7. 端到端复合自由曲面样件 | 拔模曲面拉伸 → `surface_extend` → 级联裁剪 #1 & #2 → `thicken(2mm)` → `delete_quilt` 清理辅助面组，最终体积 `1979.2034 mm³`，剩余非空面组 `1` | `true` |

## SDK 探针结论

- `PRO_FEAT_EXTEND=989`：通过 `PRO_FEAT_CR_INCOMPLETE_FEAT` + `ProFeatureElemtreeExtract` 提取默认树，确认 `PRO_E_STD_CURVE_COLLECTION_APPL (2124)` 直接挂在根层。`PRO_E_SURF_EXTEND_TYPE`: `2`=`"same"`、`3`=`"tangent"` 实机通过；`0` 再生 `status=6`、`1` `create_code=-1`，保持 Fail-Closed。
- `PRO_FEAT_REMOVEBODY=1307`（`ProRemoveBody.h`）：原生三元素树一次通过。
- `PRO_FEAT_RM_SURF=1243`（`ProRemoveSurf.h`）：`PRO_SURFCOLL_QUILT_SRFS` 与 `PRO_SURFCOLL_SINGLE_SURF` 均实测通过，标准化选用 `PRO_SURFCOLL_QUILT_SRFS`。
- `surface_boundary_fill`（四边两方向）：Route A `create_code=0 / extract_code=-18`；Route B（`Probbl.h` 直建，`TAN_COND_TYPE=0/1/2`）`create_code=-2`，确认免常驻回调路径在 Creo 10 上被内核阻塞。

## 离线门禁与未测范围

- 绑定全量单测：`tools/test_unit.py`（`run_id=cea0ca6854ee400982cc0fd380c786c8`，提交 `a44539ba4537d605b01e22429f515cf211b5eccb`，`dirty=false`，源码指纹 `33e29c7bbf3b0360cbc78c0ff92f70ca5ca9f30897dd6be3db78a6899b40f736`，`source_file_count=1051`）共登记 `6255` 项，`0` 失败 / `0` 错误 / `14` 跳过，耗时 `465.844s`；`CLEAN_TREE_SMOKE_MODULES` 5 套件解压冒烟在 `tools/package.py` 内实跑通过（1,424 文件）。
- 其他离线门禁：`check_native_layout.py`、`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py`、`check_worktree_clean.py`、`check_release_records.py --version 0.122.0`、`ruff check` 与 `clang-format --dry-run --Werror` 均退出码 0。
- 注：`test_v0122_surface_tier1_live.py` 在递增 `version.py` 至 `0.122.0` 之前执行（因此门控提示串摘要曾显示 `0.121.0`）；此后仅执行 `clang-format` 排版与 `DeleteBodyOp.bodies` 的 `StrictInt` 收紧，无语义或 C++ 逻辑变更。
- 未测范围：Creo 9 / 12.4 跨版本复测、本轮未重跑全量 56 场景黑盒（上版 `v0.121.0` `run_id=e21456` 56/56 全绿）、`FEAT-257` 独立机器 B / SW 消费端跨端复核。

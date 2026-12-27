# RELEASE-0.128.0 发布记录

- **版本**：`0.128.0`（MINOR）- 上一版本：`0.127.0`（Tag `v0.127.0`，Commit `5e16f90f2e09f00e15b135049d70932dd21abc3a`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.128.0
- **远端核对状态**：已发布并完成远端四附件验证（Release `499590287`，发布时间 `2026-12-27T13:37:10Z`，Tag `v0.128.0` 指向 `e9bf064d3658bd2687c0536161280fc0c2513d8b`；`tools/check_release_assets.py --tag v0.128.0` 退出码 0，四附件 ID/大小与两个 ZIP SHA256 已回填至 [POSTCHECK](../development/RELEASE-POSTCHECK-2026-11-07.md) 的 `### v0.128.0 发布后核对`）。
- **原生构建**：修改 `native/preview.h` 与 `native/generic_dispatch.cpp`（JPEG `fit_scope` 与草图/曲线 modelitem 隐藏恢复），已通过 `bridge.py build` 重编 `creo_worker.exe`（`native/mirror_draft_sweep.cpp` 在探针后已完整还原至 HEAD 原生代码）。
- **服务声明**：`creo_server_info.crosscad` 保持 `conformance_level="L2"`、Profile `1.2.0`（`crosscad-ir@v1.2.0`）。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.128.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.128.0-source.zip.sha256` 中（包内不记录自身 SHA256）。
- 种子库归档：`MCP_CREO_MechDog-0.128.0-seed-library.zip`（确定性 SHA256 `66ab54c3f70a080202eb0efc3ea690cafa10063a7526d844d09d0be321a369e5`，两次构建一致并已回填 `docs/seed_package.json`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.128.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| BUG-380 | BUG | 已完成（0.128.0 本仓侧交付；上游导出侧 `surface_bodies` 字段移交上游） | 0.128.0 | v0.128.0 | C1 白名单补 `surface_bodies`/`keep`，隐式目标按存活未消耗片解析且 `types`/`source_ids` 对齐；自由曲面/样条工具走草图帘面原生直裁；NURBS `knots` 优先。Creo 10 场景 A 面积 1569.970 mm²、体积 3139.928 mm³，保存重载核验通过。上游 `.ir.json` 字段补写归上游导出器。 |
| BUG-381 | BUG | 已完成（0.128.0 交付） | 0.128.0 | v0.128.0 | `combine`/cut 别名账本追踪使 `mirror_body(merge_solids=true)` 降为整件镜像；独立对称 `thicken` `merge_solids=false` 走镜像源曲面草图/截面 + 原生 `sweep`/`surface_fill` 重放 + 镜像重裁加厚。Creo 10 B1 体积 3900→7800 mm³、B2 左右 3139.932 mm³ 对称，保存重载核验通过。 |
| BUG-382 | BUG | 已完成（0.128.0 本仓侧交付；上游 `README_REBUILD.md` 模板移交上游） | 0.128.0 | v0.128.0 | 手册/配方/能力地图写明 IR `side='both'` 为单侧半厚 T（总壁厚 `2T`）与原生总壁厚换算公式并警示 `README_REBUILD.md` 措辞。上游模板正文修正归上游生成器。 |
| BUG-383 | BUG | 已完成（0.128.0 本仓侧交付；上游 `manifest` 字段移交上游） | 0.128.0 | v0.128.0 | skill 区分两类 GAP、禁改几何凑 C1、`crosscad-package/1` `.stages.json` 内联 `creo_execute_plan` 串行配方与 `dry_run` 先行；回执补 `package_route_hint`/`native_stages_file` 等（场景 D 实测通过）。上游 `manifest` 两字段补写归上游导出器。 |
| BUG-384 | BUG | 已完成（0.128.0 交付） | 0.128.0 | v0.128.0 | 清除 `mirror(scope='part')` 与 `kind='body'` 非法示例，注明 `plane.axis` 为法向；`SKILL.md`、`crosscad_interop.md`、`lessons.md`、`sweep.md`、`families_surface.py` 同步勘误，相关单测断言通过。 |
| BUG-385 | BUG | 已完成（0.128.0 交付） | 0.128.0 | v0.128.0 | `inherited_body_labels` 消除 cut 标签作为 `main_body` 的 `CROSSCAD_BODY_LABEL_NOT_INDEPENDENT` 误报；compact ≤8 GAP 完整保留 `message`（场景 D 4 GAP 逐字一致、`native_called=false`），`compatibility` 补 `message`。 |
| BUG-386 | BUG | 已完成（0.128.0 交付） | 0.128.0 | v0.128.0 | JPEG `fit_scope='solids'` 按实体紧包络取景（`viewport_model_bbox_basis='solid_tessellation'`）并隐藏草图/曲线后精确恢复；Creo 10 场景 C 双次导出验证通过。 |

## Creo 10.0.0.0 实机证据表

全部写实场景 `verify_mode` 完成保存重载核验（`saved_file_reloaded_and_verified=true`），运行环境：Windows x64、`D:\my\MCP_CREO_MechDog` 子进程直载工作区 `src` + 已重编 `creo_worker.exe`（宿主常驻 MCP 进程仍加载启动时旧 Python 代码，需重连后生效）。

| 场景 | 覆盖 ID | Job ID / 方式 | 关键实测数值 | 结论 |
| --- | --- | --- | --- | --- |
| A：NURBS `knots` + `trim_surface` 帘面直裁 + `thicken` | BUG-380 | `d1969aef62b743a79bf7797d832e6c2e` | 裁后面积 `1569.97045 mm²`（解析约 1570.8），`symmetric` 总壁厚 2.0 mm 体积 `3139.9275 mm³`，活动材料体 1 | 通过 |
| B1：`combine` cut 别名 + 唯一存活体整件镜像 | BUG-381 / BUG-385 | `ab94d6959b2d489885c4d27d2f5cb62c` | 参考半框 `3900.0 mm³` → 合并总体积 `7800.0 mm³`，bbox x∈[-65,65] 对称，无 `CROSSCAD_BODY_LABEL_NOT_INDEPENDENT` | 通过 |
| B2：独立 `thicken` `merge_solids=false` 确定性重放 | BUG-381 | `9e82eefe4e3644ecba43eca3433ac168` | 右参考镜片 `3139.9321 mm³`，合并后两镜片总体积 `6279.8660 mm³`（2×右误差 `2.8e-7`），`active_material_bodies=2`，bbox x∈[-31.1250, 31.1250] | 通过 |
| C：JPEG `fit_scope` 紧包络与显示隐藏恢复 | BUG-386 | 只读 `creo_export_model` 连续两次 JPEG | 默认 `solids` bbox min=[5,-10,0]/max=[35,10,4]（不被 z=-140 曲面/曲线拉偏），`restore_status='restored'`；第二次 `all_geometry` 仍 `hidden_curve_feature_count>=1` 证明第一次已恢复 | 通过 |
| D：compact GAP 完整回执与包路由提示 | BUG-383 / BUG-385 | `creo_execute_ir(response_detail='compact')` 离线拒收 | 4 个 GAP `message` 与 `compile_sw_graph` 逐字一致，`total_gap_count=4`/`truncated_gap_count=0`、`native_called=false`，`package_route_hint`/`native_stages_file` 正确 | 通过 |

## 相对上一正式包核对（上一版本：0.127.0）

| 项目 | 上一版（0.127.0） | 本版（0.128.0） | 结论 / 注册影响 |
| --- | --- | --- | --- |
| `native/third_party` 原字节（含 `json.hpp`、第三方许可） | 未变 | 未变 | 一致，无第三方更新 |
| 回调指纹（`sha256-repo-lf-v1`） | 未变 | 未变 | 回调源码未改，无需重新注册回调（仍建议升级后核对注册状态） |
| `creo_worker.exe` | 已重编（`ir_source_assembly.cpp`） | 已重编（`preview.h`/`generic_dispatch.cpp` JPEG `fit_scope` 与曲线 modelitem 隐藏恢复） | 升级方需重编/使用新 worker 并重连 MCP |
| `protk.dat` / 注册表路径 | 未变 | 未变 | 无影响 |

## 门禁绑定与未测范围

- 全量单测通过：本候选提交绑定 `tools/test_unit.py` 本轮全量单测报告 `build/unit_test_report.json`（`version=0.128.0`、`success=true`、完成态 run_state 与源码指纹 `source_fingerprint` 一致，无失败、无错误）；
- 绑定单测实测摘要：`run_id=be664cd2d1b4414cac7bd6ef8ea52707`，`tests_run=6345`，`failures=0`，`errors=0`，`skipped=14`，耗时 `446.125s`，`source_fingerprint=3073175bddefe77415d89628979317bacca0185d561e0fe197238b0864bcc30b`，`success=true`。

- 台账与开放范围：本仓 `BUG-380`–`BUG-386` 七项本仓侧修复均已交付并归档至 `docs/BACKLOG_COMPLETED.md`，`docs/BACKLOG.md` 开放项回到 **3** 项（`FEAT-123`、`FEAT-032`、`FEAT-257`）。其中 `BUG-380`/`BUG-382`/`BUG-383` 的上游 SW 导出器侧字段/模板修正不在本仓交付边界，已在完成档案与上方说明如实注明并移交上游跟踪。
- 未测范围：未在本机 Creo 12.4.0.0（无 12.4 安装）与 Creo 9（无 SDK）实机复测；未重跑全量 56 场景公开 MCP 黑盒与 SW 2026 跨端消费端腿；`FEAT-257` 独立机器 B / SW 跨端复核保持开放；超出 C1 子集的非标准形态继续 Fail-Closed。

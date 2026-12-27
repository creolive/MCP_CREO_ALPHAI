# 发布记录：MCP_CREO_MechDog 0.127.0

- **版本**：`0.127.0`（MINOR）- 上一版本：`0.126.0`（Tag `v0.126.0`，Commit `b96d3d9ad5e7bbcaa707c1dedef2e6749cc4f6e2`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.127.0
- **远端核对状态**：准备态（发布前预填；远端四附件验证与 Release ID / 发布时间将在发布后回填至 [POSTCHECK](../development/RELEASE-POSTCHECK-2026-11-07.md) 的 `### v0.127.0 发布后核对` 与 `docs/releases/0.127.0.json`）。
- **原生构建**：Stage 1（`crosscad-ir@v1.2.0` 升锁与 Profile `1.2.0` 收口）零 C++ 改动；合入的 `codex/feat-257-reload-evidence` 含 `native/ir_source_assembly.cpp` 1 行装配 `inertia` 导出，已通过 `bridge.py build` 确认 `creo_worker.exe` 为最新构建。
- **服务声明**：`creo_server_info.crosscad` = `{"package_version": "1.2.0", "profiles_supported": ["1.2", "1.1", "1.0"], "export_default": "1.0", "extensions_namespace": "creo", "conformance_level": "L2"}`（严格保持 `"L2"`）。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.127.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.127.0-source.zip.sha256` 中（包内不记录自身 SHA256）。
- 种子库归档：`MCP_CREO_MechDog-0.127.0-seed-library.zip`（确定性 SHA256 `21f53c250aae00bdb163abb65d5775c5f26f890a09c0faa7262d39a061729b5f`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.127.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| DEV-144 | DEV | 已完成（0.127.0 交付） | 0.127.0 | https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.127.0 | 升锁 `crosscad-ir@v1.2.0`，拆除 `NEW_PROFILE_120` 临时豁免，冻结 `surface_cut`/`var_fillet` 契约，缺省 `box` 基准面统一为 `front`（`+Z`）；38 夹具对拍 47/47 零差异、L1 16/16、L2 14/14；Creo 10 实机 7/7 `PASS_CORE_STRICT`。 |
| BUG-379 | BUG | 已完成（0.127.0 交付） | 0.127.0 | https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.127.0 | `tools/crosscad_evidence.py` 仅将 PR #7 核实的 `F3`/`F6` 标为 `solidworks`，其余一律 `hand_authored`；补齐 `N1~N4` 与线性变半径 `surface_cut_var_fillet` SI 解析基准，单测通过。 |
| FEAT-257 | FEAT | 部分交付（Creo 侧补证合入 0.127.0；SW 消费端复核开放） | 0.127.0（部分交付） | https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.127.0 | 合入 `reload_evidence.py`、重开截面绑定、已提交组件别名绑定、装配 `inertia` 导出（`native/ir_source_assembly.cpp`）、首凸台偏移方向修复及 BR-03 `N1~N4` 实机验收。SW 消费端单文件入口、选区与负例仍待复核。 |

## 离线一致性门禁（Stage 1）

| 门禁 | 结果 | 结论 |
| --- | --- | --- |
| `tools/crosscad_parity_check.py --conformance-dir D:\my\CrossCAD-IR` | `crosscad_ir_version="1.2.0"`, `builtin_checked=9`, `conformance_checked=38`, `total_checked=47`, `discrepancy_count=0`, `ok=true` | 通过 |
| `crosscad-ir conformance run --level L1 --cad creo` | `total=38, passed=16, failed=0, skipped=22` | 通过 |
| `crosscad-ir conformance run --level L2 --cad creo` | `total=38, passed=14, failed=0, skipped=24` | 通过 |
| `test_crosscad_*.py` + `test_v0122_surface_tier1` + `test_doc_drift` + `test_feat257_reload_evidence` | 268 + 12 + 5 + 4 = 289 项全部通过（0 失败 / 0 错误） | 通过 |

## Creo 10.0.0.0 实机 7 件 L3 证据表（全部 `verify_mode="final_reload"`、`saved_file_reloaded_and_verified=true`）

| 目标 | 链路 | Job ID | `volume_rel` | `surface_area_rel` | `bbox_abs_m` | `cg_dist_m` | `principal_inertia_rel` | `principal_axis_deg` | 结论 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `N1_sketchframe_aligned_revTrue.ir.json` | `hand_authored -> creo` | `2aec52d33f924706b3deac1a45c20af3` | `0.0` | `0.0` | `0.0` | `0.0` | `1.63e-16` | `0.0` | `PASS_CORE_STRICT` |
| `N2_canonical_aligned_revFalse.ir.json` | `hand_authored -> creo` | `0e34a090c9a54ee9b604bc6d78ee9836` | `0.0` | `0.0` | `0.0` | `0.0` | `1.63e-16` | `0.0` | `PASS_CORE_STRICT` |
| `N3_canonical_aligned_revTrue.ir.json` | `hand_authored -> creo` | `f7ae328a26574a6baeee479fff07dd9e` | `0.0` | `0.0` | `0.0` | `0.0` | `1.63e-16` | `0.0` | `PASS_CORE_STRICT` |
| `N4_canonical_flipped_revTrue.ir.json` | `hand_authored -> creo` | `b53eae4b4c1d4e13884058ea6fdb77c9` | `0.0` | `0.0` | `0.0` | `0.0` | `1.63e-16` | `0.0` | `PASS_CORE_STRICT` |
| `surface_cut_var_fillet.json` | `hand_authored -> creo` | `06d0a877364b4b3fac7325b5c55f35de` | `1.37e-07` | `4.58e-06` | `0.0` | `6.89e-09` | `4.13e-07` | `0.001008` | `PASS_CORE_STRICT` |
| `catia_plate_with_hole_fillet` | `catia -> creo` | `ec2d81eff1024cb4a32d1c4796e76920` | `2.66e-09` | `2.85e-09` | `0.0` | `2.59e-08` | `5.55e-07` | `1.55e-05` | `PASS_CORE_STRICT` |
| `catia_stepped_flange_block` | `catia -> creo` | `be41e060b674466f812f7151a913d827` | `3.08e-10` | `1.25e-09` | `0.0` | `4.28e-08` | `2.98e-06` | `5.44e-05` | `PASS_CORE_STRICT` |

- `N4` 按预期输出 `CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED` 告警。
- `surface_cut_var_fillet.json` Creo 10 实测原始值交叉对账 CATIA B30：`volume_m3 = 7.19924988e-05`（CATIA `7.19923008e-05`）、`surface_area_m2 = 0.013789285`（CATIA `0.01378928`）、`COG_m = [-4.130e-06, -3.088e-06, 0.00749983]`（CATIA `[-4.2e-06, -3.2e-06, 0.0074998]`）、`tight_bbox_m = [[-0.04, -0.03, 0.0], [0.04, 0.03, 0.015]]`（完全一致）。
- 两套 CATIA `v1.1.0` 原生交接包下载前均核验 SHA-256 与官方声明逐字节一致：`catia_plate_with_hole_fillet`（`ir=bcd37c3708e1e713f7c5bfa98f8a493dbad5b82e4485386656f6fc24121cd548`、`baseline=cd4334f46161562d46aa383c37bdbbb777bb99e03fea1c335f38e91cb1a273fc`）；`catia_stepped_flange_block`（`ir=239f5cf3a01ef1ac87ab4a56a7b45d7a513edc8046d55e733a49b367cb104e54`、`baseline=916e64b9974dcd10b39dfb5f89363b4f2bc199bcfbb8fdb53e4d02f18ac61a46`）。

## 相对上一正式包核对（上一版本：`0.126.0`）

| 项目 | 上一版（0.126.0） | 本版（0.127.0） | 结论 / 注册影响 |
| --- | --- | --- | --- |
| `native/third_party` 原字节（含 `json.hpp`、第三方许可） | 未变 | 未变 | 一致，无第三方更新 |
| 回调指纹（`sha256-repo-lf-v1`） | 未变 | 未变 | 无需重新注册回调 |
| `creo_worker.exe` | 已重编（`surface_trim`/`mirror_draft_sweep`） | 已重编（合入 `FEAT-257` `native/ir_source_assembly.cpp` 1 行 `inertia` 导出） | 升级方需重编 worker 并重连 MCP |
| `protk.dat` / 注册表路径 | 未变 | 未变 | 无影响 |

## 门禁绑定与未测范围

- 全量单元测试与打包冒烟将在干净 LF 隔离 worktree（`main` 合入提交、独立 `.venv` 安装 `requirements-dev.txt`）上执行并通过 `tools/package.py` 绑定；具体 `run_id`、源码指纹及远端校验结果见发布后回填。
- 未测范围：未重跑全量 56 场景公开 MCP 黑盒、Creo 9 / 12.4 跨版本实机对照与 SW 2026 消费端实机腿；`FEAT-257` 独立机器 B / SW 消费端跨端复核仍开放。

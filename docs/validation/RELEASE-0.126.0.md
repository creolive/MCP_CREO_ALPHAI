# 发布记录：MCP_CREO_MechDog 0.126.0

- **版本**：`0.126.0`（MINOR）- 上一版本：`0.125.1`（Tag `v0.125.1`，Commit `7740ae4f1dc5ed7f829077174080a9761cfd62f5`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.126.0
- **远端核对状态**：发布后执行，当前未验证（发布后运行 `tools/check_release_assets.py --tag v0.126.0` 并回填 `docs/releases/0.126.0.json` 与 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- **原生构建**：含 C++ 改动（`native/surface_trim.cpp`、`native/mirror_draft_sweep.cpp`），**已重编 `creo_worker.exe`**（`worker_build_identity` 源码摘要匹配，实机验证通过）。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.126.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.126.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- 种子库归档：`MCP_CREO_MechDog-0.126.0-seed-library.zip`（SHA256 `584a85332ec43c68bcc7f221d88f3dc8c2686c5fdceffb9b09065a6696d340b3`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.126.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| FEAT-260 | FEAT | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `surface_sweep` C1 新增开放 `line`/`arc` 截面单链沿正交平面内开放路径单链扫掠；Creo 12.4 实机 `t1_surface_sweep`（`job_id=ba9026b1617946dcaf3c4faca68953bf`）面积 `5350.650692637033 mm²`、`trajectory_start_verified=true`、保存重载核验通过。 |
| FEAT-261 | FEAT | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `mirror_body` 受限纳入 C1（C1 **35/38**）：回放特征镜像与唯一活动体整件合并镜像两类正路子集实机通过（体积 `12000.0` / `16000.0` / `2400.0 mm³`），超子集 Fail-Closed 附 `quilt` 镜像指引。 |
| BUG-373 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `trim_surface` 离线 GAP 精确区分前序候选不唯一与目标类型超 C1 平面子集，附原生 `surface_trim` 草图刀与 `kept_quilt_id` 镜像 hint；眼镜全 IR GAP 收敛至真实 4 项。 |
| BUG-374 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | 同计划以 `quilt_feature`/`feature` 标签镜像 `surface_trim` 结果在预检拒绝（原生报错同步指引），推荐两步 `kind='quilt'` + `kept_quilt_id` 镜像（实机加厚体积 `3460.660193 mm³` 对源侧 `3460.66034 mm³`）。 |
| BUG-375 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `OperationValidationError` 区分嵌套实体缺 `'type'`（识别误传 IR `kind` 并给原生语法换算示例）与顶层缺 `'op'`，单测覆盖四类输入。 |
| BUG-376 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `surface_trim` 回执新增 `kept_quilt_visit_code_name` 与 `kept_quilt_source_note` 并同步字段分级；实机 `job_id=e76c1fe986394977bd7575b72574b25e` 验证 `PRO_TK_E_NOT_FOUND` 正常回退说明与 `kept_quilt_id=67`。 |
| BUG-377 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `creo_server_info.skill_sync` 源码版本不一致时输出 `startup_stale=true` 与重连/`creo_get_recipe` 提示；`check_doc_drift.py` 新增 Skill 基线版本检查并通过。 |
| BUG-378 | BUG | 已完成（0.126.0 交付） | 0.126.0 | v0.126.0 | `loft_append` 的 `append_loft_callback_free` 在能力地图与参考文档明确标注为内部 Python 辅助函数而非公开 op。 |

## 实机与 CrossCAD-IR 一致性证据

| 门禁 / 场景 | 实测结果 | 结论 |
| --- | --- | --- |
| `tools/live_tests/test_v0122_feedback_quickwins_live.py`（Creo 12.4.0.0，合并 `0.124.0` 后实机通过 `stamp=98343590`，合并 `0.125.1` 后离线回归覆盖新增 CATIA/M3 分支） | 5 组实机场景全部通过（含眼镜全图剩余 4 GAP 精确断言、T1 扫掠面积、T2 三种镜像体积、T4 预检拦截、草图刀自由曲面裁剪与 T6 新回执字段），全部 `saved_file_reloaded_and_verified=true`；另探针验证 `kind='quilt'` 镜像加厚体积 `3460.660193 mm³` 对源侧 `3460.66034 mm³` | 通过 |
| `tools/crosscad_parity_check.py --conformance-dir <CrossCAD-IR v1.1.2>` | `builtin=9`, `conformance=27`, `total=36`, `discrepancy_count=0` | 通过 |
| `crosscad-ir` conformance `run_conformance(level='L1'/'L2', cad='creo')` | L1：`total=27, passed=9, failed=0, skipped=18`；L2：`total=27, passed=7, failed=0, skipped=20` | 通过 |
| `tests/unit/test_release_integrity.py` 等 106 项定向合并回归 | 106 项全部通过（含 55 项发布完整性/打包门禁测试） | 通过 |

## 门禁绑定与未测范围

- 全量单元测试报告（`build/unit_test_report.json`）、`tools/dev_check.py`、`tools/check_release_records.py --version 0.126.0` 与 `tools/package.py` 解压冒烟在 `main` 发布合并提交（`dirty=false`）的干净隔离工作区执行绑定，发布后回填至 `docs/development/RELEASE-POSTCHECK-2026-11-07.md` 与本文发布后核对段。
- 未测范围：未重跑全量 56 场景公开 MCP 黑盒、Creo 10 / Creo 9 跨版本实机对照与 SW 2026 跨端实机腿；`hem` 与超子集 `trim_surface`/`mirror_body` 保持 Fail-Closed（走文档原生绕行路线）；`FEAT-257` 仍待独立机器 B / SW 消费端跨端实机复核。

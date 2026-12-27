# MCP_CREO_MechDog 0.126.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.125.1

## 本版亮点（运动眼镜 CrossCAD IR 反馈快赢包：`FEAT-260` / `FEAT-261` / `BUG-373`–`BUG-378`）

本版包含 C++ 改动（`native/surface_trim.cpp`、`native/mirror_draft_sweep.cpp`），**需重编 `creo_worker.exe`**；公开工具维持 130 个，默认工具面维持 `compact=20`，内置种子 12 枚，内置工程配方 15 篇。本版同时合并了 `0.125.1`（`DEV-143` 分色装配实机展示与原图收录）、`0.125.0`（CrossCAD-IR M3：`CR-09` CATIA 源方向/点轴通孔、`CR-08` L3 证据生成器，服务声明保持 L2）、`0.123.0`（M1）与 `0.124.0`（M2 Profile `1.2` 批）全部已发布能力，并拉齐 `crosscad-ir/1.2` 显式 `extrude_direction_basis` 规则（`CR-05`）。

1. **`FEAT-260`：`surface_sweep` C1 开放截面链扫掠**：
   - 保留原有「原点 XY 圆截面 + 沿 +Z 单直线」子集；新增开放 `line`/`arc` 截面单链（1–32 段、首尾不闭合、不分支、连接容差 `0.01 mm`）沿正交平面内开放 `line`/`arc` 路径单链扫掠。
   - 截面平面须垂直路径起点切向（`|dot(u,t)| <= 1e-3`）；内嵌截面坐标按 `P_center - P_start` 投影平移到原生 `(u, v)`，带 `profile_frame` 与 `trajectory_start="start"`，输出告警 `INLINE_OPEN_CHAIN_SWEEP_SECTION`。
2. **`FEAT-261`：`mirror_body` 受限纳入 C1（C1 达 35/38）**：
   - 仅支持 `bodies` 单元素列表、`merge_solids` 严格布尔、`plane.datum` 为 `front`/`top`/`right` 且无 `face`。
   - 静态账本 `_prior_active_solid_bodies` 保守追踪活动实体；两条正路子集：可回放源 `extrude`/`revolve`/`sweep`（非 cut/surface）映射 `mirror(kind='feature')`（区分 `keep_original` 合并/新体回放），或 `merge_solids=true` 且目标证明为唯一活动实体时映射 `mirror(kind='part')` 整件合并镜像。
   - 其余情况（`thicken` 体 `merge_solids=false`、`combine` 目标账本不明等）保持 Fail-Closed `GAP_UNSUPPORTED_SUBMODE` 并给原生 `kind='quilt'` 镜像 hint。剩余非 C1 零件词表节点仅 `hem`。
3. **`BUG-373`：裁剪目标 GAP 精确诊断**：`_source` 区分前序非草图候选不唯一与目标片类型超出 C1 平面 `trim_surface`/`offset` 子集，hint 给出原生 `surface_trim`（`tool.kind='sketch'` 帘面自动展开）与两步 `kind='quilt'` 镜像路线。眼镜全 IR 在 `crosscad-ir/1.2` 下 GAP 从 6 项收敛为 4 项（且均为真实超子集原因）。
4. **`BUG-374`：`surface_trim` 面组镜像预检与指引**：`surface_trim` 原位重修剪不拥有独立 `PRO_QUILT` geomitem；`adapt_feature_mirrors` 入口新增同计划标签守卫（原生标签镜像前即拒绝，不误伤数字 ID 或非 trim 标签），原生报错文本与参考文档统一指引两步 `kind='quilt'` + `kept_quilt_id` 镜像。
5. **`BUG-375`–`BUG-378`：诊断、回执、手册与文档治理**：
   - `validation_errors.py` 区分嵌套实体缺 `'type'`（识别误传 IR `kind` 并给出原生 `type/center/radius` 语法示例）与顶层缺 `'op'`。
   - `surface_trim` 回执新增 `kept_quilt_visit_code_name`（`PRO_TK_E_NOT_FOUND`）与 `kept_quilt_source_note` 说明 `-4` 正常回退（旧字段保持不变，并同步字段分级投影）。
   - `creo_server_info` 在源码版本与启动版本不一致时为 `skill_sync` 附加 `startup_stale=true` 与重连/`creo_get_recipe` 指引；`tools/check_doc_drift.py` 新增 Skill 基线版本一致性检查。
   - 文档明确 `loft_append` 的 `append_loft_callback_free` 为内部 Python 辅助函数而非公开 op，并补充 `surface_sweep`/`mirror_body`/裁剪镜像手册与 `mapping_matrix.json` 契约说明。

## 门禁与实机证据摘要

- 实机验收（Creo 12.4.0.0）：`tools/live_tests/test_v0122_feedback_quickwins_live.py` 全场景通过（合并最新 `main`（含 `0.125.1`）后实机回归同样全通过，`stamp=98343590`），所有写入均 `saved_file_reloaded_and_verified=True`：
  - `t1_surface_sweep`：`job_id=ba9026b1617946dcaf3c4faca68953bf`，面积 `5350.650692637033 mm²`，`trajectory_start_verified=True`。
  - `mirror_body` 三子集：`job_id=29adbdb9ba524908b8bae1c8ec80bf19`（体积 `12000.0 mm³`）、`15a166de42084add8f35d996edb2049a`（`16000.0 mm³`、2 独立体）、`3fd16f77d96a442b9ce55ed22c503856`（`2400.0 mm³`、表面积 `1600.0 mm²`）。
  - 自由曲面草图刀裁剪与 T6 回执：`job_id=e76c1fe986394977bd7575b72574b25e`（`kept_quilt_id=67`、`kept_quilt_visit_code_name="PRO_TK_E_NOT_FOUND"`、保留面积 `4188.458340606405 mm²`）。
- 离线门禁：`crosscad_parity_check.py` 对拍 **36/36 零偏差**，`crosscad-ir conformance run` L1（9/9）与 L2（7/7）全通过；打包门禁在 `main` 发布合并提交上绑定执行。
- 全量单元测试通过（以本版绑定的 `tools/test_unit.py` 报告与发布后回填为准），完整绑定信息与发布证据见 [RELEASE-0.126.0.md](../validation/RELEASE-0.126.0.md) 与 [RELEASE-POSTCHECK-2026-11-07.md](../development/RELEASE-POSTCHECK-2026-11-07.md)。

## 升级提示与未测范围

- **必须重编 `creo_worker.exe`**（本版修改了 `native/surface_trim.cpp` 与 `native/mirror_draft_sweep.cpp`）；升级源码后需在客户端重连/重启 MCP 服务以加载新的 Python 工具代码与 `creo-modeling` Skill（启动同步会更新已安装 Skill）。
- 新依赖提醒：自 `0.123.0` 起 `requirements.txt` 包含 `crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.2`，安装或升级时请同步安装 `requirements.txt`。
- 未测范围：未重跑全量 56 场景黑盒、Creo 10 / Creo 9 跨版本实机对照与 SW 2026 跨端实机腿（沿用 DEV-140 口径：本机 Creo 12.4 实机场景 + 离线门禁闭环）；`hem`、超子集 `trim_surface`/`mirror_body` 仍保持 Fail-Closed，走文档给定的原生混合路线；`FEAT-257` 仍保留独立机器 B / SW 消费端跨端复核余项。

# MCP_CREO_MechDog 0.127.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.126.0

## 本版亮点（`DEV-144` / `BUG-379` / `FEAT-257` Creo 侧补证）

本版公开工具维持 **130** 个，默认工具面维持 **`compact=20`**，内置种子 12 枚，内置工程配方 15 篇。`crosscad-ir@v1.2.0` 升锁与 Profile `1.2.0` 冻结收口本身为纯 Python / 文档 / 测试变更（零 C++ 改动）；因本版一并合入 `codex/feat-257-reload-evidence` 中 `native/ir_source_assembly.cpp` 的 1 行装配 `inertia` 导出，**已重编 `creo_worker.exe`**。服务能力声明 `creo_server_info.crosscad.conformance_level` 严格保持 **`"L2"`**。

1. **`DEV-144`：升锁 `crosscad-ir@v1.2.0` 与 Profile `1.2.0` 冻结契约收口**：
   - `requirements.txt`、`requirements.lock.txt`、`.github/workflows/checks.yml` 与 `docs/INSTALL.md` 统一升锁至 MIT 官方标签 `wudahua/CrossCAD-IR@v1.2.0`。
   - 拆除 `src/creo_mechdog/crosscad/profile.py` 与 `exporter.py` 中针对 `NEW_PROFILE_120`（`surface_cut` / `var_fillet`）的临时预览豁免分支，Layer 1 校验 100% 零豁免直通 `crosscad_ir.validate()`。
   - **`surface_cut` 冻结收口**（Issue #11 选项 A）：Layer 1 仅接受 `side ∈ {"positive", "negative"}`（默认 `"positive"` = 切除 `+normal` 一侧、保留 `-normal` 一侧），离线拒收 `flip_side`、`flip` 及 `"flip"` / `"side1"` / `"side2"`。
   - **`var_fillet` 冻结收口**（选项 A）：`edges` 顶层必填且非空（禁 `edge_index` 等拓扑下标），拒收 `radii` 字段，`control_points` 与 `start_radius`+`end_radius` 严格 `oneOf` 互斥。
   - **缺省 `box` 基准面统一**：`compiler.py` 中无 `ref` 的 `box` 默认基准面由 `top`（`+Y`）改为 `front`（`+Z`），与冻结夹具 `surface_cut_var_fillet.json`、`MCP_CATIA_MechDog 1.1.0` 及 Creo 原有 `creo-ir/1.0` 口径一致；显式 `ref={"datum":"top"}` 保持不变。
2. **`BUG-379`：手写夹具证据出处规则与解析基准补齐**：
   - `tools/crosscad_evidence.py` 仅将 CrossCAD-IR PR #7 核实的 `F3`/`F6` 标为 `solidworks`，其余夹具及 BR-03 `N1~N4`、`surface_cut_var_fillet.json` 默认标为 `hand_authored`。
   - 补齐 `N1~N4`（含 `N4` 翻转 Y 轴质心 `y = -0.005 m`）与线性变半径 `surface_cut_var_fillet` 的 SI 解析基准（与 CATIA B30 实测交叉核对全部落入 `core_strict` 容差）。
3. **`FEAT-257` Creo 侧补证子项合入（SW 消费端跨端复核仍开放）**：
   - 合入 `src/creo_mechdog/crosscad/reload_evidence.py`、装配检查点 `recheck_fn` 复核、已提交组件别名摘要绑定、同文件源端装配惯量补证（含 `native/ir_source_assembly.cpp` 导出 `inertia`）、`model_queries.py` 超 32 KiB 摘要引导与首凸台偏移基准方向修复。

## 门禁与实机证据摘要

- **离线一致性门禁**：`tools/crosscad_parity_check.py --conformance-dir <CrossCAD-IR v1.2.0>` 对拍 **47/47 零差异**（内置 9 + 夹具 **38/38**）；`crosscad-ir conformance run` **L1（16 通过 / 0 失败）**与 **L2（14 通过 / 0 失败）** 全通过。
- **Creo 10.0.0.0 实机 7/7 新目标全通过**（全部 `PASS_CORE_STRICT`、6/6 全非空指标、`verify_mode="final_reload"`、`saved_file_reloaded_and_verified=true`）：
  - BR-03 `N1~N4`（`hand_authored -> creo`）：4/4 体积/面积/包围盒/质心误差 `0.0`，主惯量相对误差 `1.63e-16`（`N4` 正常发出 `CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED`）。
  - `surface_cut_var_fillet.json`（`hand_authored -> creo`）：体积相对误差 `1.37e-07`、表面积 `4.58e-06`、质心 `6.89e-09 m`、主惯量 `4.13e-07`、主轴 `0.0010°`（与 CATIA B30 实测吻合）。
  - 首次真实 **`catia -> creo`** 联调（2 套 `MCP_CATIA_MechDog v1.1.0` 原生交接包）：`catia_plate_with_hole_fillet`（`vol_rel=2.66e-09`）与 `catia_stepped_flange_block`（`vol_rel=3.08e-10`）均一次通过 `PASS_CORE_STRICT`。
- **全量单元测试通过**（以本版发布提交绑定报告与发布后回填为准），完整证据表见 [RELEASE-0.127.0.md](../validation/RELEASE-0.127.0.md) 与 [RELEASE-POSTCHECK-2026-11-07.md](../development/RELEASE-POSTCHECK-2026-11-07.md)。

## 升级提示与未测范围

- 因合入 `FEAT-257` 对 `native/ir_source_assembly.cpp` 的 1 行修改，升级源码后需**重编 `creo_worker.exe`** 并重启/重连 MCP 服务以加载新版 Python 代码与 `crosscad-ir@v1.2.0`。
- 依赖升级：`requirements.txt` / `requirements.lock.txt` 已更新为 `crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.2.0`，请同步更新虚拟环境依赖。
- 未测范围：未重跑全量 56 场景公开 MCP 黑盒、Creo 9/12.4 跨版本对照与 SolidWorks 2026 消费端实机腿；`FEAT-257` 仍待独立机器 B / SW 消费端跨端复核；`hem` 与超子集 `trim_surface`/`mirror_body` 保持 Fail-Closed。

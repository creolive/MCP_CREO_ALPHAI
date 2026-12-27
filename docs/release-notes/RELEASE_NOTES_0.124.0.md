# MCP_CREO_MechDog 0.124.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.123.0

## 本版亮点（CrossCAD-IR 阶段二 M2 Profile `1.2` 批：`CR-05` + `CR-03` + `CR-04` + `CR-07`）

本版为**纯 Python / 文档 / 测试变更，无需重编 `creo_worker.exe`**；公开工具维持 130 个，默认工具面维持 `compact=20`，内置种子 12 枚，内置工程配方 15 篇。

1. **`CR-05`：Profile `1.2` 校验规则全面对齐**：
   - `crosscad-ir/1.2` 缺失 `extrude_direction_basis` 时无条件报 `MISSING_EXTRUDE_DIRECTION_BASIS`（覆盖实体与纯曲面图，绝不在 `validate_profile` 中静默补齐）。
   - Layer 1 节点出现 `face_index`/`edge_indices`/`edge_conditions`/`select_all_edges` 统一报 `TOPOLOGY_INDEX_IN_EXCHANGE`。
   - `tools/crosscad_parity_check.py` 扩展 Profile `1.2` 语料（内置 9 组 + `CrossCAD-IR` 27 条合规夹具），实现 **36/36 零偏差**；L1（9/9）与 L2（7/7）全通过。
   - 注：`wudahua/CrossCAD-IR` 当前最新正式标签仍为 `v1.1.2`（已内置 `profile-1.2.0.json` 与全部 1.2 规则），因此 `requirements*.txt` 继续锁定已发布标签 `@v1.1.2`；待上游发布 `v1.2.0` 标签后只需单行升锁并同步 Pre-03（`surface_cut`/`var_fillet`）。
2. **`CR-03`：落地 `extensions_used` / `extensions_required` 完整扩展机制**：
   - 未在 `extensions_used` 中声明的 `extensions.<ns>`（以及未纳入 `extensions_used` 的 `extensions_required`）在 Profile `1.2` 离线拒收 `EXTENSION_UNDECLARED`。
   - 异构命名空间（如 `solidworks`/`catia`）仅出现在 `extensions_used` 时不阻塞编译，忽略并在顶层 `warnings` 记录 `EXTENSION_IGNORED:<ns>` 与具体 JSON 键路径（`compact`/`full`/`dry_run` 与 `conformance-adapter` 均透出）。
   - 异构命名空间出现在 `extensions_required` 时离线拒收 `EXTENSION_REQUIRED_UNSUPPORTED`（`native_called=false`，附命名空间与键路径明细，压缩态 `error_summary` 完整保留）。
   - 本端 `creo` 命名空间照常放行且无多余告警。
3. **`CR-04`：导出器扩展声明、写盘前硬自检与版本闸门**：
   - `exporter.py` 仅在导出图确实存在 `extensions.creo` 时写入 `extensions_used: ["creo"]`；若含几何影响字段则同步写入 `extensions_required: ["creo"]`（保证 `extensions_required ⊆ extensions_used`）。
   - 导出 `crosscad-ir/1.2` 时（零件与装配）均显式写入 `extrude_direction_basis: "sketch_frame"`。
   - 落盘前通过 `_self_check_exported_graph` 强制调用 `crosscad_ir.validate()` 自检；不通过则记阻塞 GAP `GAP_EXPORT_CONTRACT_INVALID` 并拒写磁盘（`normalize-creo` 与 `export-analysis` 均受控）。
   - 默认导出版本闸门保持 `DEFAULT_SCHEMA_VERSION = "crosscad-ir/1.0"`。
4. **`CR-07`：`creo_server_info` 新增 `crosscad` 能力声明**：
   - `creo_server_info()` 返回对象新增 `crosscad` 块，包含 `package_version`、`profiles_supported: ["1.2", "1.1", "1.0"]`、`export_default: "1.0"`、`extensions_namespace: "creo"` 与 `conformance_level: "L2"`（严格不填 `"L3"`）。

## 升级提示、门禁与未测范围

- **无需重编 `creo_worker.exe`**；更新源码后重启 MCP 服务即可生效。
- 全量单元测试通过（以本版绑定的 `tools/test_unit.py` 报告与发布后回填为准）；`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py`、`crosscad_parity_check.py` 与 `crosscad-ir conformance run --level L1/L2` 均退出码 0，完整记录见 [RELEASE-0.124.0.md](../validation/RELEASE-0.124.0.md)。
- 未测范围：本版零 C++ 改动，未重跑 Creo 10/9/12.4 实机建模与全量 56 场景黑盒；上游 `wudahua/CrossCAD-IR@v1.2.0` 正式标签发布后的依赖升锁与阶段三（`CR-09` CATIA 源接收 + `CR-08` L3 实机证据生成）待后续推进；`FEAT-257` 仍保留独立机器 B / SW 消费端跨端复核。

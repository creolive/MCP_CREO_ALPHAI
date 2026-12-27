# 发布记录：MCP_CREO_MechDog 0.124.0

- **版本**：`0.124.0`（MINOR）- 上一版本：`0.123.0`（Tag `v0.123.0`，Commit `a41b21b33a6b74abeee2a3d1e93ad845e16c838f`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.124.0
- **远端核对状态**：已验证（GitHub Release `499080629`，非草稿、非 Pre-release；创建于 `2026-12-27T02:06:14Z`，发布于 `2026-12-27T02:06:40Z`；附注标签 `v0.124.0` 对象 `2c5307123f8088de3b3eee265bf0f88805a2e22e`，目标提交 `10245994d180e81d353fbf68f26596af835e2b07`；`tools/check_release_assets.py --tag v0.124.0` 退出码 0，输出 `v0.124.0: four assets downloaded and verified; both sidecars match; release body self-proof verified`）。
- **原生构建**：纯 Python / 文档 / 测试变更，**无需重编 `creo_worker.exe`**。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.124.0-source.zip`（SHA256 `65c6173acb4ef2eb995379ac35fbae8151022ed74a0a7230faaff404ff19c990`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.124.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- 种子库归档：`MCP_CREO_MechDog-0.124.0-seed-library.zip`（SHA256 `83fdcf0ba90cae3b3186253f525bf43431d20c62b91053edc33c2b343a76639b`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.124.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| FEAT-257 | FEAT | 部分交付（保持开放，待独立机器 B / SW 消费端跨端复核） | 0.124.0 | v0.124.0 | 完成 CrossCAD-IR 阶段二 M2 Profile `1.2` 批（`CR-05` 严格 `MISSING_EXTRUDE_DIRECTION_BASIS` 与 `TOPOLOGY_INDEX_IN_EXCHANGE`、`CR-03` `extensions_used`/`extensions_required` 完整语义与告警/拒收、`CR-04` 导出器按需扩展声明与写盘前 `crosscad_ir.validate()` 硬自检及 `1.0` 默认闸门、`CR-07` `creo_server_info.crosscad` L2 能力声明）。 |

## CrossCAD-IR M2 一致性与对拍证据（离线，`native_called=false`）

| 门禁 | 实测结果 | 退出码 |
| --- | --- | ---: |
| `tools/crosscad_parity_check.py --conformance-dir D:\my\CrossCAD-IR` | `builtin=9`, `conformance=27`, `total=36`, `discrepancy_count=0` | 0 |
| `crosscad-ir conformance run --level L1 --cad creo` | `total=27`, `passed=9`, `failed=0`, `skipped=18` | 0 |
| `crosscad-ir conformance run --level L2 --cad creo` | `total=27`, `passed=7`, `failed=0`, `skipped=20` | 0 |
| `tests/unit/test_crosscad_*.py` | `240/240` 全部通过（含新增 `test_crosscad_extensions.py` 15 项） | 0 |

## 离线门禁与未测范围

- 绑定全量单测：`tools/test_unit.py`（`run_id=88c67973419346b59789159cb7f008f6`，提交 `10245994d180e81d353fbf68f26596af835e2b07`，`dirty=false`，源码指纹 `ea241788d5c756c3b32a210fad193ab89c4c8ea25ab99212a0b0b16f56f10893`，`source_file_count=1054`）共登记 `6274` 项，`0` 失败 / `0` 错误 / `22` 跳过，耗时 `428.125s`；`CLEAN_TREE_SMOKE_MODULES` 5 套件解压冒烟在 `tools/package.py` 内实跑通过（1,433 文件）。
- 其他离线门禁：`tools/dev_check.py`（`lint_findings=0`、`unformatted_files=0`、`cpp_files_checked=132`、`python_files_checked=880`、3 项离线验收全通过）、`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py` 与 `check_release_records.py --version 0.124.0` 均退出码 0。
- 未测范围：本版零 C++ 改动，未重跑 Creo 10 / 9 / 12.4 实机与全量 56 场景黑盒；上游 `wudahua/CrossCAD-IR@v1.2.0` 标签发布后的依赖升锁与阶段三（`CR-09`/`CR-08`）待后续排期；`FEAT-257` 仍待独立机器 B / SW 消费端跨端实机复核。

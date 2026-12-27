# 发布记录：MCP_CREO_MechDog 0.124.0

- **版本**：`0.124.0`（MINOR）- 上一版本：`0.123.0`（Tag `v0.123.0`，Commit `a41b21b33a6b74abeee2a3d1e93ad845e16c838f`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.124.0
- **远端核对状态**：发布后执行，当前未验证（发布后运行 `tools/check_release_assets.py --tag v0.124.0` 并回填 `docs/releases/0.124.0.json` 与 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- **原生构建**：纯 Python / 文档 / 测试变更，**无需重编 `creo_worker.exe`**。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.124.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.124.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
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

- 全量单元测试报告（`build/unit_test_report.json`）、`tools/dev_check.py`、`tools/check_release_records.py --version 0.124.0` 与 `tools/package.py` 解压冒烟将在 `main` 合并提交上执行绑定，发布后回填至 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`。
- 未测范围：本版零 C++ 改动，未重跑 Creo 10 / 9 / 12.4 实机与全量 56 场景黑盒；上游 `wudahua/CrossCAD-IR@v1.2.0` 标签发布后的依赖升锁与阶段三（`CR-09`/`CR-08`）待后续排期；`FEAT-257` 仍待独立机器 B / SW 消费端跨端实机复核。

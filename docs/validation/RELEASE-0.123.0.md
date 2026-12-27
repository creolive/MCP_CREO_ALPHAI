# 发布记录：MCP_CREO_MechDog 0.123.0

- **版本**：`0.123.0`（MINOR）- 上一版本：`0.122.0`（Tag `v0.122.0`，Commit `a44539ba4537d605b01e22429f515cf211b5eccb`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.123.0
- **远端核对状态**：已验证（GitHub Release `499065567`，非草稿、非 Pre-release；创建于 `2026-12-27T01:43:23Z`，发布于 `2026-12-27T01:43:38Z`；附注标签 `v0.123.0` 对象 `3e1997884d2137f2055ccff0bbaddbc35bb2c09f`，目标提交 `a41b21b33a6b74abeee2a3d1e93ad845e16c838f`；`tools/check_release_assets.py --tag v0.123.0` 退出码 0，输出 `v0.123.0: four assets downloaded and verified; both sidecars match; release body self-proof verified`）。
- **原生构建**：纯 Python / 文档 / Skill / CI 变更，**无需重编 `creo_worker.exe`**。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.123.0-source.zip`（SHA256 `81306dae84ec406875674a88c0e297209555c80b196597a3fb1e7e45306d5632`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.123.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- 种子库归档：`MCP_CREO_MechDog-0.123.0-seed-library.zip`（SHA256 `8554cdfe9e972fd8d2f6c4fca9cf55944c20f1b8b625d9f3d6a2e9499f880f3d`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.123.0-seed-library.zip.sha256` 与 `docs/seed_package.json` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| FEAT-257 | FEAT | 部分交付（保持开放，待独立机器 B / SW 消费端跨端复核） | 0.123.0 | v0.123.0 | 合并 C00–C05 离线硬核验（显式布尔重载与作业/修订强绑定、断线连续 `running` 防重提、选区独立重开截面测量、双向 `interior_point`/方向统一、`run_analysis_file` 整装单文件入口）与 K01–K02 开发 Skill 更新，并完成 CrossCAD-IR `v1.1.2` M1 接入（`CR-01`/`CR-02`/`CR-06`/`AG-01`：文档重定向与漂移门禁、`crosscad_ir.validate()` 接入与 32/32 零偏差对拍、离线 `conformance-adapter` L1 9/9 & L2 7/7 通过并接入 CI）。 |

## CrossCAD-IR v1.1.2 一致性与对拍证据（离线，`native_called=false`）

| 门禁 | 实测结果 | 退出码 |
| --- | --- | ---: |
| `tools/crosscad_parity_check.py --conformance-dir D:\my\CrossCAD-IR` | `builtin=5`, `conformance=27`, `total=32`, `discrepancy_count=0` | 0 |
| `crosscad-ir conformance run --level L1 --cad creo` | `total=27`, `passed=9`, `failed=0`, `skipped=18` | 0 |
| `crosscad-ir conformance run --level L2 --cad creo` | `total=27`, `passed=7`, `failed=0`, `skipped=20` | 0 |
| `tests/unit/test_crosscad_*.py` | `225/225` 全部通过（0 失败 / 0 错误） | 0 |

## 离线门禁与未测范围

- 绑定全量单测：`tools/test_unit.py`（`run_id=498806144e53413cab80817a6213e982`，提交 `a41b21b33a6b74abeee2a3d1e93ad845e16c838f`，`dirty=false`，源码指纹 `d51b900c62c3bf940d970c81edf386dea692e8cfb3b54a04cd24ea02afd2421f`，`source_file_count=1053`）共登记 `6259` 项，`0` 失败 / `0` 错误 / `22` 跳过，耗时 `455.343s`；`CLEAN_TREE_SMOKE_MODULES` 5 套件解压冒烟在 `tools/package.py` 内实跑通过（1,429 文件）。
- 其他离线门禁：`tools/dev_check.py`（`lint_findings=0`、`unformatted_files=0`、`cpp_files_checked=132`、`python_files_checked=879`、3 项离线验收全通过）、`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py` 与 `check_release_records.py --version 0.123.0` 均退出码 0。
- 未测范围：本版零 C++ 改动，未重跑 Creo 10 / 9 / 12.4 实机与全量 56 场景黑盒；CrossCAD-IR M2（`CR-03`/`CR-04`/`CR-05`/`CR-07`）与 M3（`CR-08`/`CR-09`）待 `CrossCAD-IR@v1.2.0` 发布后推进；`FEAT-257` 仍待独立机器 B / SW 消费端跨端实机复核。

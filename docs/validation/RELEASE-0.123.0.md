# 发布记录：MCP_CREO_MechDog 0.123.0

- **版本**：`0.123.0`（MINOR）- 上一版本：`0.122.0`（Tag `v0.122.0`，Commit `a44539ba4537d605b01e22429f515cf211b5eccb`）
- **发布日期**：2026-12-27
- **GitHub Release**：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.123.0
- **远端核对状态**：发布后执行，当前未验证（发布后运行 `tools/check_release_assets.py --tag v0.123.0` 并回填 `docs/releases/0.123.0.json` 与 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
- **原生构建**：纯 Python / 文档 / Skill / CI 变更，**无需重编 `creo_worker.exe`**。

## 四件发布附件

- 源码归档：`MCP_CREO_MechDog-0.123.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.123.0-source.zip.sha256` 中（远端四附件核对详情见 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`）。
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

- 全量单元测试报告（`build/unit_test_report.json`）、`tools/dev_check.py`、`tools/check_release_records.py --version 0.123.0` 与 `tools/package.py` 解压冒烟将在 `main` 合并提交上执行绑定，发布后回填至 `docs/development/RELEASE-POSTCHECK-2026-11-07.md`。
- 未测范围：本版零 C++ 改动，未重跑 Creo 10 / 9 / 12.4 实机与全量 56 场景黑盒；CrossCAD-IR M2（`CR-03`/`CR-04`/`CR-05`/`CR-07`）与 M3（`CR-08`/`CR-09`）待 `CrossCAD-IR@v1.2.0` 发布后推进；`FEAT-257` 仍待独立机器 B / SW 消费端跨端实机复核。

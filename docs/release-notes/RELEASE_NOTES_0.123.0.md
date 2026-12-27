# MCP_CREO_MechDog 0.123.0 版本说明

发布日期：2026-12-27 · 版本类型：MINOR · 上一版本：0.122.0

## 本版亮点（CrossCAD-IR v1.1.2 M1 契约接入与 `FEAT-257` 离线互操作加固）

本版为**纯 Python / 文档 / Skill / CI 变更，无需重编 `creo_worker.exe`**；公开工具维持 130 个，默认工具面维持 `compact=20`，内置种子 12 枚，内置工程配方 15 篇。

1. **接入跨软件唯一事实源 `wudahua/CrossCAD-IR@v1.1.2`（MIT，M1 阶段 `CR-01`/`CR-02`/`CR-06`/`AG-01`）**：
   - **`CR-01` 文档单一事实源与漂移门禁**：`docs/interop/MECHDOG_EXCHANGE_PROFILE.md` 与 `docs/interop/MATE_ALIGNMENT_CALIBRATION.md` 顶部置顶规范唯一事实源重定向提示；`tools/check_doc_drift.py` 新增 `_check_crosscad_ir_doc_alignment` 检查重定向提示、PEP 508 Git Tag 锁定一致性与已安装 `crosscad_ir.__version__` 对齐（附回归单测）。
   - **`CR-02` Layer 1 契约双阶段接入与零偏差对拍**：`requirements.txt` 与 `requirements.lock.txt` 通过 PEP 508 Git Tag 锁定 `crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.2`；`src/creo_mechdog/crosscad/profile.py` 新增 `crosscad_ir_contract_version()` 并接入 `crosscad_ir.validate()`（完整保留 Creo Layer 2 GAP 诊断与 `v0.122.0` 1.2 预览节点向后兼容）；新增离线对拍脚本 `tools/crosscad_parity_check.py`，在内置 5 样本 + 27 条 `CrossCAD-IR@v1.1.2` 夹具上实现 **32/32 零偏差**。
   - **`CR-06` 离线一致性适配器与 CI 门禁**：新增 `python -m creo_mechdog.crosscad conformance-adapter --level L1|L2 --in <in> --out <out>`（纯离线 `native_called=false`，无隐式归一化），实测通过 `CrossCAD-IR@v1.1.2` **L1（9/9，0 失败）** 与 **L2（7/7，0 失败）** 全部 Creo 夹具并接入 `.github/workflows/checks.yml`。
   - **`AG-01` 协作规则**：`AGENTS.md` 新增 7 条 CrossCAD-IR 协作约束，`CLAUDE.md` 与 `docs/INSTALL.md` 同步命令与锁定依赖说明。
2. **合入 `FEAT-257` 离线互操作加固（C00–C05）与开发 Skill 更新（K01–K02）**：
   - 强化 `creo-analysis/1` 回执核验（显式布尔 `saved_file_reloaded_and_verified` 与 `job_id`/`model_id`/`revision`/`payload_sha256` 强绑定）、装配断线恢复连续 `running` 防重提守卫、选区独立重开截面测量取证（缺证据标 `unverified`）、双向 `interior_point`/方向语义统一，以及 `run_analysis_file` 整装单文件运行入口。
   - 同步更新 `.agents/skills/creo-mechdog-dev/`（K01–K02）与 `.agents/skills/creo-modeling/SKILL.md` 基线至 `0.123.0`。

## 升级提示、门禁与未测范围

- **无需重编 `creo_worker.exe`**；已有开发环境更新源码后请同步安装锁定依赖（`python -m pip install -r requirements.lock.txt` 或在开发机将 `crosscad-ir` 指向匹配 `v1.1.2` 的本地源码）并重启 MCP 服务。
- 全量单元测试通过（以本版绑定的 `tools/test_unit.py` 报告与发布后回填为准）；`check_backlog_counts.py`、`check_doc_links.py`、`check_doc_drift.py`、`crosscad_parity_check.py` 与 `crosscad-ir conformance run --level L1/L2` 均退出码 0，完整记录见 [RELEASE-0.123.0.md](../validation/RELEASE-0.123.0.md)。
- 未测范围：本版无 C++ 原生执行器改动，未重跑 Creo 10/9/12.4 实机建模与全量 56 场景黑盒（沿用 `v0.122.0` 实机 7/7 与 `v0.121.0` 黑盒 56/56 证据）；CrossCAD-IR M2（`crosscad-ir/1.2` 统一与 `crosscad_ir.baseline` 切换）待 `CrossCAD-IR@v1.2.0` 发布后排期；`FEAT-257` 仍保留独立机器 B / SW 消费端跨端复核。

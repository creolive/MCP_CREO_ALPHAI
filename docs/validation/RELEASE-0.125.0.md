# 发布记录：MCP_CREO_MechDog 0.125.0

- 上一版本：0.124.0（Tag `v0.124.0`，Commit `10245994d180e81d353fbf68f26596af835e2b07`）
- 发布日期：2026-12-27
- GitHub Release：https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.125.0
- 远端核对状态：已验证（GitHub Release `499144191`，非草稿、非 Pre-release，创建于 `2026-12-27T03:42:21Z`，发布于 `2026-12-27T03:42:37Z`）。2026-12-27（北京时间）使用 `PYTHONUTF8=1` 运行 `tools/check_release_assets.py --tag v0.125.0`，退出码 0，输出 `v0.125.0: four assets downloaded and verified; both sidecars match; release body self-proof verified`。
- 原生构建：零 C++ 改动，无需重编 `creo_worker.exe`。

## 四件发布附件

- 源码归档 `MCP_CREO_MechDog-0.125.0-source.zip` 的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.125.0-source.zip.sha256` 中。
- 种子库归档 `MCP_CREO_MechDog-0.125.0-seed-library.zip`（两次构建 SHA256 `7c51a63d87fd6ec094acb42f2e4404e1b5f297cb66743155134f619d0f0c636d`）的摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.125.0-seed-library.zip.sha256` 中。

| 附件 | 字节数 | 远端 API SHA256 |
| --- | ---: | --- |
| `MCP_CREO_MechDog-0.125.0-seed-library.zip` | 672,554 | `7c51a63d87fd6ec094acb42f2e4404e1b5f297cb66743155134f619d0f0c636d` |
| `MCP_CREO_MechDog-0.125.0-seed-library.zip.sha256` | 108 | `a04089ca2746c1bb5b431dbfbaea3c61f53c50a0ac6b2aa598cc01ad6b01d77c` |
| `MCP_CREO_MechDog-0.125.0-source.zip` | 6,507,023 | `bce965a98df3b24c6035df20c2b5f910be7a2b4d0a3606e1992882153c14fc67` |
| `MCP_CREO_MechDog-0.125.0-source.zip.sha256` | 102 | `4c331e8bcc446d375ba079a428d6a0f119b6464659ce5e7f1c6106382685299b` |

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| FEAT-257 | FEAT | 部分交付（保持开放，待独立机器 B / SW 消费端跨端复核） | 0.125.0 | v0.125.0 | CrossCAD-IR M3（`CR-09`、`CR-08`）支持 CATIA 来源方向解析和点轴通孔，新增 L3 证据生成器。Creo 10 实机 7 个夹具均通过保存重载和六项几何比较。服务声明保持 L2。 |

## Creo 10.0.0.0 实机验证

逐件 `creo_execute_ir` 建模，全部 `verify_mode="final_reload"` 且 `saved_file_reloaded_and_verified=true`。重载后按统一密度 1 g/cm³ 读取质量属性，用解析几何独立计算六项指标。`crosscad-ir` 1.1.2 校验本地 `evidence/creo`（含旧证据两份），`files=9 errors=0`。

| 夹具 | 作业 ID | 体积 mm³ | 质心 Z mm | L3 | 警告 |
| --- | --- | ---: | ---: | --- | --- |
| `dual_verified_plate` | `9891d36246f14ca6b17ff652255945c5` | 94390.575049 | 10.000000 | PASS_CORE_STRICT | 无 |
| `F1_creo_sketchframe_flipped_revFalse.ir` | `1f0d7a525b0a421d876506a7038862dc` | 48000.000000 | -10.000000 | PASS_CORE_STRICT | 无 |
| `F2_creo_sketchframe_flipped_revTrue.ir` | `7c662b5d65974d6cb5a51c096fdcdec5` | 48000.000000 | 10.000000 | PASS_CORE_STRICT | 无 |
| `F3_sw_canonical_flipped_revFalse.ir` | `e6d138fd9d394e5c9a285a1d6f3869bd` | 48000.000000 | 10.000000 | PASS_CORE_STRICT | CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED |
| `F4_control_normal_revFalse.ir` | `544dfe3dec8341b5a593658373fcc52a` | 48000.000000 | 10.000000 | PASS_CORE_STRICT | 无 |
| `F5_backface_creo_sketchframe_revFalse.ir` | `60215d8098294dc89958b0d0e18b0756` | 102000.000000 | -1.029412 | PASS_CORE_STRICT | 无 |
| `F6_backface_sw_canonical_revTrue.ir` | `6a7fb350976f4a33966616b96ebac0ec` | 96000.000000 | 0.000000 | PASS_CORE_STRICT | CROSSCAD_OFFSET_FACE_FLIPPED_FRAME_KEPT, zero_material_delta |

F6 按 ADR-003 的兼容语义，凸台在基体内，体积不增加。圆角板初次向板外切孔失败，修正 CATIA 点轴通孔方向后重新建模通过。README 另两件示例 `turned_part` 和 `bracket` 也完成保存重载。

## 离线证据与未测范围

对拍 36 项零差异。L1 通过 9、跳过 18，L2 通过 7、跳过 20，均零失败。CrossCAD 专项 251 项通过。

干净 LF 隔离工作树 `a1bc4d4c8d5e85e516eaccd39165b5c9c95ed7a9`（`dirty=false`），源码指纹 `1d60f1f2e52d701a7437f9f4acb3231336f97a404f1b3b27e86b0d078942fc7c`。独立虚拟环境 `dev_check.py` 通过，3 项离线验收通过。全量单元测试通过（`run_id=2c86be24eef5422f87687e4b89422ec4`，`tests_run=6285`，`failures=0`，`errors=0`，`skipped=23`）。源码 ZIP 解压后 5 套冒烟测试通过。

未运行 Creo 9 / 12.4、CATIA 或 SW 实机、可选扫掠及全部黑盒场景。本次未向规范仓推送证据。

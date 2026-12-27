# 发布记录：MCP_CREO_MechDog 0.125.1

- 上一版本：0.125.0（Tag `v0.125.0`，Commit `a1bc4d4c8d5e85e516eaccd39165b5c9c95ed7a9`）
- 发布日期：2026-12-27
- 远端核对状态：已验证（GitHub Release `499166222`，非草稿、非 Pre-release；创建于 `2026-12-27T04:17:12Z`，发布于 `2026-12-27T04:17:30Z`；附注标签 `v0.125.1` 对象 `e284b43a7bf6697cf330c6a1ff5040a085485db4`，目标提交 `7740ae4f1dc5ed7f829077174080a9761cfd62f5`；`tools/check_release_assets.py --tag v0.125.1` 退出码 0）。
- 原生构建：零 C++ 改动，无需重编 `creo_worker.exe`。

## 四件发布附件

- Release: https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.125.1
- 源码归档 `MCP_CREO_MechDog-0.125.1-source.zip`（SHA256 `8c8b6e3c636a5bb9efc0fb3c95178dfc23f7eee985830f66b678fe603e357b7d`）的 SHA256 摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.125.1-source.zip.sha256` 中。
- 种子库归档 `MCP_CREO_MechDog-0.125.1-seed-library.zip`（两次构建 SHA256 `84fa1c85a4598ea5fda9557c2968009337d6339bc54c0083bd12823a7583d0f2`）的摘要记在同名 sidecar 文件 `MCP_CREO_MechDog-0.125.1-seed-library.zip.sha256` 中。

## 逐 ID 状态核对

| ID | 类型 | 状态 | 交付版本 | 实际 Release | 交付摘要与核验 |
| --- | --- | --- | --- | --- | --- |
| DEV-143 | DEV | 已完成 | 0.125.1 | v0.125.1 | README 三套实机装配图、分色与干涉数据、源码包图片清单。 |

## Creo 10.0.0.0 实机记录

图片由本轮展示制作时的服务 0.125.0 在 Creo 中导出。三套装配均经 `final_reload` 保存重载，逐件核对颜色，按当前姿态执行精确干涉检查。此补丁仅更新展示、打包及发布资料，未做运动仿真、制造验证或跨版本实机复测。

| 装配 | 零件种类 | 重载后分色匹配 | 干涉 | JPEG 导出作业 |
| --- | ---: | ---: | ---: | --- |
| 五缸星形活塞机构 | 16 | 113/113 | 0 | `2ef1fd3c938b476da17617c44aa9caf1` |
| 双链轮滚子链传动 | 9 | 116/116 | 0 | `1774ac66f1b84f198b46148e5c5df41a` |
| 行星齿轮组 | 8 | 25/25 | 0 | `d2ab2af4c3514f10ac947b5cd2638b86` |

## 离线验证

全量单元测试报告绑定发布提交。源码包检查覆盖三张原图和 README 图片链接。

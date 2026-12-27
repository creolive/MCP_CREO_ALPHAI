# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

与用户沟通使用中文。上面导入的 AGENTS.md 是仓库规则的唯一来源（台账准入、Toolkit 单通道、合入 `main` 的发布要求、实机授权、汇报格式等），本文件不重复这些规则，只补充命令速查和需要跨多个文件才能看懂的架构地图。

## 命令

在仓库根目录执行（Windows x64，Python 3.12+）。解释器写成 `.venv/Scripts/python.exe`（正斜杠相对路径，Git Bash 与 PowerShell 7 都能直接运行）；[开发入口](docs/DEVELOPMENT.md#命令与检查)里的 `.\.venv\Scripts\python.exe` 是同一个解释器。

```bash
.venv/Scripts/python.exe tools/dev_check.py --work-item <ID>                 # 统一门禁：Ruff、格式基线、离线验收、全量单测；报告写入 build/development_check.json
.venv/Scripts/python.exe tools/dev_check.py --skip-unit                      # 跳过全量单测（风格检查和离线验收仍会跑）
.venv/Scripts/python.exe tools/test_unit.py                                  # 只跑全量单测，报告写入 build/unit_test_report.json
.venv/Scripts/python.exe -m unittest tests.unit.<模块>.<用例类>.<方法> -v      # 单个用例或模块（tests/unit 是包）
.venv/Scripts/python.exe -m unittest discover -s tests -p test_job_query.py  # 根 tests/ 的历史用例（tests/ 本身不是包）
.venv/Scripts/python.exe tools/check_native_layout.py                        # 原生布局门禁：翻译单元、行数上限、身份清单
.venv/Scripts/python.exe tools/check_doc_links.py                            # 改了文档或台账后运行
.venv/Scripts/python.exe tools/check_doc_drift.py                            # 检查文档/配方/skill 中的 op 是否与 schema 漂移
.venv/Scripts/python.exe tools/check_backlog_counts.py                       # 台账 ID 计数
.venv/Scripts/python.exe -m creo_mechdog.crosscad conformance-adapter --help # CrossCAD-IR L1/L2 黑盒合规适配器（不连 Creo）
.venv/Scripts/python.exe tools/test_mcp.py --offline                         # MCP 契约离线回归（dev_check 已含，单独跑用于定位）
.venv/Scripts/python.exe tools/mcp_gate.py                                   # 几何回归与分阶段测速门禁，默认离线；实机加 --live --confirm-session-usable
.venv/Scripts/python.exe bridge.py build                                     # 编译或复用原生执行器（需本机 SDK 与 MSVC；占 Toolkit 锁，通道忙时立即报 busy）
.venv/Scripts/python.exe bridge.py status                                    # 会话状态
.venv/Scripts/python.exe bridge.py environment                               # 环境自检（都输出 JSON）
.venv/Scripts/python.exe -m creo_mechdog                                     # 启动服务（stdio）
```

- 首次配置在 PowerShell 里运行 `.\setup.ps1 -CreoRoot '<Creo 安装根目录>'`：建 `.venv`、编译执行器、生成 `config.json`；排错见[安装说明](docs/INSTALL.md)。
- 单测用标准库 `unittest`，不是 pytest。定向运行的结果只用于定位，最终结论仍以 `dev_check.py` 全量为准。`tools/test_unit.py` 默认把 `CREO_MCP_TOOL_PROFILE` 设为 `full`（生产默认是 `compact`），直接用 `unittest` 跑与工具清单有关的用例时留意这一点。
- Python 改完用 `.venv/Scripts/python.exe -m ruff check <文件>` 和 `-m ruff format <文件>`；C++ 改完用 `.venv/Scripts/clang-format.exe -i --style=file <文件>`；两个工具的版本锁定在 `requirements-dev.txt`，`dev_check.py` 会核对。
- CI（[checks.yml](.github/workflows/checks.yml)）在 `main`、`codex/**` 的推送和 PR 上运行：windows-latest 加 Python 3.12，没有 Creo 和 SDK，依次跑 `check_backlog_counts.py`、`check_doc_links.py`、`dev_check.py`。所以统一门禁必须不连 Creo 也能通过，原生构建和实机验收只能在本地做。
- 新增包内子包时同步 `pyproject.toml` 的 `[tool.setuptools] packages`，并按开发入口用 `-m pip install --no-deps -e .` 重新同步可编辑安装。
- `tools/test_*.py` 和 `tools/live_tests/test_*.py` 是集成与实机驱动，多数默认只做离线检查，实机开关以各自的 `--help` 为准。`tests/native/*.cpp` 由这些驱动用 MSVC 现场编译：仓库没有 CMake，也不用 GoogleTest。

## 架构地图

MCP_CREO_MechDog 是只跑在 Windows 上的 stdio MCP 服务。Python 负责校验请求、调度任务和登记模型；C++17 执行器 `creo_worker.exe` 通过 PTC Creo 的 C TOOLKIT（`Pro*` API）在 Creo 进程内创建原生参数化特征。Python 不模拟 Creo，几何一律在原生端计算。

### 一次建模任务

1. `python -m creo_mechdog` 进入 `src/creo_mechdog/server.py`。lifespan 启动 `creo_startup.py` 的后台协调器拉起并连接 Creo；客户端先等 `creo_startup_status` 变为 `ready`。
2. 提交类工具进入 `generic_bridge.submit()`：先做不占通道的校验与计划改写（Pydantic 校验、`capabilities.require_available`、镜像/区域/样条切除展开、`expected_revision`），再持 `bridge.toolkit_lock` 在 `jobs/<job_id>/` 写 `request.json` 和 `job.json`，并派生脱离的 `python bridge.py run-job <job_id>` 进程。变更类工具调用随后在 `server.py` 的 `invoke()` 里内联等待至多 12 秒（`inline_wait.py`；上限 25 秒，可由环境变量 `MECHDOG_INLINE_WAIT_SECONDS` 或 `config.json` 的 `inline_wait_seconds` 调整），未结束就返回带 `job_id` 的回执。
3. runner 的 `bridge._run_job_dispatch()` 按 `job.json` 的 `kind` 分派：`generic` 到 `generic_bridge.run_generic_job()`；`adoption`、`adoption_file`、`open_file`、`session_erase`、`reconciliation` 到同名模块的 `run()`；其余走最早的 `create_plate` 路径。
4. runner 持 Toolkit 锁调用 `bridge.build_native()`：先用 `tools/generate_constants.py` 重新生成 `native/constants.inc`，再按原生源码、SDK 头文件和配置的指纹，复用或重编 `build/creo_worker.exe` 与两个回调 DLL（`creo_blend_sync.dll`、`creo_blend_loader.dll`）。
5. runner 优先把任务交给常驻热连接的 `creo_worker.exe daemon`（`worker_daemon.py` 协调，默认空闲 90 秒退出），不符合条件或出错时回退到冷启动的 `creo_worker.exe generic <job_dir>`。worker 连接 Creo，逐操作建模，按 `verify_mode` 核验（默认 `final_reload`：保存后重载核对），在任务目录写出 `native_result.json`、`native.log` 和 `output/`；冷启动进程的 stdout/stderr 另存为 `worker.log`。排查失败任务先看 `jobs/<job_id>/` 里的这几个文件。
6. runner 收尾并更新模型 revision 或记录失败；原生成功的判定以[验收与交付](docs/DEVELOPMENT.md#验收与交付)为准。客户端只轮询 `creo_get_job`；`compact` 回执按 32 KiB 预算裁剪（`model_queries.RESPONSE_BUDGET`），不能裁的测量标量列在 `results/limits.py` 的 `OUTCOME_OPERATION_KEYS`。

### Python 分层与门面

- 根目录的 `server.py`、`bridge.py`、`capabilities.py`、`schema.py` 等只是转发到 `src/creo_mechdog/` 的兼容入口，新代码写在包内。
- `creo_mechdog/bridge.py` 和 `creo_mechdog/server.py` 是门面：实现按域拆在 `bridge_parts/`、`server_parts/`，导入时绑定回门面（`bridge.<name>` 会注入 `runtime()`）。单测用 `patch.object(bridge, "<name>")`、`patch.object(server, "<name>")` 打桩，新逻辑要挂在这两个门面上，不要另起一套调度、锁或注册表。
- MCP 工具函数在 `server_parts/tools_*.py`，由 `server_parts/registry.py` 按固定顺序注册，保证 `list_tools()` 的名称和顺序稳定。只有需要独立的公开工具时才在这里加薄包装。
- `capabilities.py` 是操作登记与限制的唯一来源（`REGISTERED_OPERATIONS`、`UNAVAILABLE_OPERATIONS`、`WORKER_CONDITIONAL_OPERATIONS`）；`schema.py` 汇总 `schemas/` 里的 Pydantic 操作模型，`Operation` 联合类型决定计划里能出现哪些 `op`。`creo_capabilities` 对外展示的能力族页面在 `capabilities_parts/families_*.py`，由 `capabilities.families()` 合并。
- `server.py` 的 `_SOURCE_NAMES` 与 `bridge_parts/native_build.py` 的 `NATIVE_TUS` 已改为基于目录约定自动发现（DEV-142），新增参与运行的 `.py`/`.cpp`/`.h` 或配方文件无需手工登记清单。

### 原生执行器

- `creo_worker.exe` 由 `bridge_parts/native_build.py` 自动发现的独立翻译单元（`native/*.cpp` 排除 `pch.cpp`/`blend_sync.cpp`/`blend_loader.cpp`）链接而成，共用预编译头 `native/pch.h`；`.cpp` 之间不互相 `#include`。`blend_sync.cpp` 和 `blend_loader.cpp` 不进执行器，各自编成回调 DLL。
- 操作分派在 `native/generic_dispatch.cpp`，跨翻译单元共享的声明放 `worker_core.h`、`generic_api.h`、`generic_internal.h`，其余 helper 保持内部链接。
- `tools/check_native_layout.py`（单测会跑）约束 `generic.cpp` 不超过 1500 行、其他 `.cpp` 不超过 2000 行；新增功能尽量保持单个 TU 在 1500 行以内。
- 手写代码 include 旧版 SDK 可能缺失的头文件（如 Creo 10 没有的 `Probbl.h`）时，必须用 `__has_include` 或 `MECHDOG_HAS_*` 宏门控，`tests/unit/test_native_header_gate.py` 会逐个翻译单元检查。`native/constants.inc` 是生成物，首次 `bridge.py build` 之前不存在。

### 新增或扩展一个建模操作

按实际涉及的范围改，不是每层都要动：

| 层 | 位置 |
| --- | --- |
| 输入契约 | `schemas/` 的操作模型，以及 `schema.py` 的 `Operation` 联合类型 |
| 能力登记 | `capabilities.py`：`REGISTERED_OPERATIONS`、限制与不可用原因 |
| 准入与保护 | `generic_bridge.py`（`submit()` 起始处的校验与计划改写）、`generic_parts/preflight.py`（派发前的几何预检） |
| 原生执行 | `native/generic_dispatch.cpp` 加分派分支，实现在对应领域的 `.cpp` |
| 回执与投影 | `operation_results.py`、`job_projection.py`：full/compact 字段与不可裁剪的测量标量 |
| 公开工具 | 仅在需要独立工具时：`server_parts/tools_*.py` 加薄包装并进 `registry.py` |
| 测试与文档 | `tests/unit/` 回归、`tools/test_<feature>.py` 驱动；同步语法参考、兼容矩阵和工作卡 |

查 Toolkit API 的官方依据时按 [Creo TOOLKIT 指南](docs/development/CREO_TOOLKIT_GUIDE.md)的顺序：本机目标版本的头文件、官方说明、官方示例，最后才是仓库里的旧用法。`tools/sdk_decl.py <API 名>` 可以按 `config.json` 的 `creo_root` 在本机 SDK 头文件里定位声明，但它只摘录 `extern`/`typedef` 并去掉注释，查不到不代表 SDK 不支持，所有权和错误码要回去读原始头文件。文档与本节不一致时，以代码和门禁为准。

### Claude Code 专属提示

- 搜索限定在 `src/`、`native/`、`tools/`、`tests/`、`docs/`。`jobs/`、`models/`、`build/`、`.venv/` 体积大，`references/` 是上千个 SDK 参考头文件，从仓库根全量搜会很慢而且噪声多。
- 如果本机有其他客户端（WorkBuddy、Codex 等）正通过 MCP 使用这份检出目录，改源码会直接影响它们：`native/` 一变，下一次任何客户端提交的任务都会按指纹重编译并在真实 Creo 会话里执行新代码；Python 一变，已启动的服务进程仍是旧代码，但它为每个任务新派的 `run-job` 进程加载的是磁盘上的新代码。原生改动尽量一次改到可编译，并留意 `creo_server_info` 的 `source_changed_since_startup`。
- `.agents/skills/` 里的两个 skill 不会被 Claude Code 自动加载，按任务直接读：改 MCP 源码或原生代码读 [creo-mechdog-dev](.agents/skills/creo-mechdog-dev/SKILL.md)，只通过 MCP 工具建模读 [creo-modeling](.agents/skills/creo-modeling/SKILL.md)。
- `tools/check_doc_links.py` 只扫 `README.md`、`AGENTS.md` 和 `docs/`，不扫本文件；改了这里的链接要自己核对。

### 文档清理约束

裁剪与归档规则在 [docs/README.md](docs/README.md)；删除旧文档前先打 `archive/pre-docs-cleanup-v<版本>` 标签并推送。

- 删改章节前先查入站锚点，`tools/check_doc_links.py` 守卫全部活跃文档链接与锚点；`tools/check_doc_drift.py` 守卫文档/配方/skill 中的 `"op"` 名称与代码一致。
- 语法参考已按域拆至 `docs/reference/*.md`，配方唯一数据源为 `src/creo_mechdog/recipes/`；Markdown 与 JSON 行尾已通过 `.gitattributes` 统一为 LF（`seed_library/` 与 `docs/validation/**/originals/` 除外）。
- `seed_library/` 属于哈希锁定的分发产物，改动会改变种子包摘要，只能随发版重打包。

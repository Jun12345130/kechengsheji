# 项目进度记录（progress.md）

> 用途：记录"现在做到哪里、下一步做什么"。换会话/换人接手时，**先读本文件**即可恢复上下文。
> 本文件只记事实与状态，不写规则、不写完整计划：
> - 红线、边界、纪律 → [project.md](./project.md)
> - 全阶段计划与验收编号 → [plan.md](./plan.md)
> - 接口字段/枚举/算法口径 → [接口契约草案.md](./接口契约草案.md)（权威规格，保留不删）
>
> 更新方式：每完成一个阶段、每解决一个阻塞问题，立即更新 §1 与 §2，并在 §7 追加一行记录。

---

## 1. 当前快照

| 项目 | 状态 |
|---|---|
| 快照日期 | 2026-12-10 |
| 当前阶段 | **阶段七（收尾与交付）已完成；V1–V185 全部通过，项目进入交付维护** |
| 已完成验收编号 | 阶段一 `V1–V28`、阶段二 `V29–V63`、阶段三 `V64–V84`、阶段四 `V85–V108`、阶段五 `V109–V145`、阶段六 `V146–V175`、阶段七 `V176–V185`（全部通过） |
| 未开工验收编号 | 无 |
| 后端 | Django 5.2.19 + DRF；`catalog`、`imports`、`simulation`、`runs`、`results` 五个 app，`results` 为只读聚合无迁移；导入仅支持 CSV；新增 `seed_demo_data` 演示数据命令 |
| 前端 | Vue 3 + Vite，14 条路由；投档运行与结果五页均已联调，`npm run build` 通过 |
| 数据库 | MySQL 8 `gz_admission`；测试数据已清空，仅保留账号与 seed 演示版本 `v-demo-seed`（draft，可随时重建） |
| 服务端口 | 后端 8000，前端 5173（Vite 监听 `::1`，用 `http://localhost:5173/` 访问；代理 `/api` → `127.0.0.1:8000`） |
| 阻断项 | 无。交付内容见 [README.md](./README.md) |

> 开工前提醒：本机 MySQL 未随系统启动时，`manage.py` 任何命令都会报
> `2003 Can't connect to MySQL server on '127.0.0.1'`，先启动 MySQL 服务即可，不是代码问题。

---

## 2. 阶段状态表

| 阶段 | 内容 | 验收编号 | 状态 |
|---|---|---|---|
| 一 | 环境搭建 + 认证 + 分页/错误体/幂等基线 + 前端骨架 | V1–V28 | ✅ 已完成 |
| 二 | `catalog` 基础数据 CRUD（数据版本 + 六类实体） | V29–V63 | ✅ 已完成 |
| 三 | 数据导入（CSV、模板、dry_run、部分成功） | V64–V84 | ✅ 已完成 |
| 四 | 数据生成 + 规则参数 + 梯度预览 | V85–V108 | ✅ 已完成 |
| 五 | 运行生命周期 + 预检 + 四批次投档算法 | V109–V145 | ✅ 已完成 |
| 六 | 结果查询 + 统计 + CSV 导出 + 运行对比 | V146–V175 | ✅ 已完成 |
| 七 | 收尾：文档、演示脚本、全链路回归与交付 | V176–V185 | ✅ 已完成 |

各阶段允许改动范围、禁止改动清单与逐条验收标准，见 [plan.md](./plan.md) 对应章节，不要凭记忆施工。

---

## 3. 已完成阶段证据摘要

### 3.1 阶段一（V1–V28）

- 后端 `config/settings.py`：MySQL + PyMySQL、DRF `IsAuthenticated` 全局默认、CORS、分页配置、simpleui、时区 `Asia/Shanghai`。
- 认证：DRF Token；`operator` / `viewer` 两组，组名即角色；`IsOperator` 权限类；登录/当前用户/登出接口。
- 统一错误体 `{code, message, detail, field_errors, trace_id}` 与 `X-Trace-Id` 响应头。
- `Idempotency-Key` 幂等中间层（10 分钟窗口，同 key 异 body → 409）。
- 前端：Vite 工程、路由守卫、Axios 封装（自动注入 Token）、布局与 14 个页面骨架。

### 3.2 阶段二（V29–V63）

| 验收项 | 结果 |
|---|---|
| `manage.py test catalog` | **47 项全部通过** |
| `manage.py check` | 0 issues |
| 真实 HTTP 联调脚本 | **34 / 34 通过**（meta、数据版本、六类 CRUD、权限、锁定、幂等） |
| 浏览器验收 V59 | 6 个页面正常；高中新增/编辑/删除可用；数据版本新建/复制提示正确；viewer 写按钮禁用 |
| V61 `npm run build` | 成功，无报错 |
| V63 登录回归 | `login` 返回 role=operator → `me` 200 → `logout` 200 → `me` 401 |

- 分页修正：曾多返回 `next`/`previous`，已在 `backend/core/pagination.py` 重写 `get_paginated_response`，严格只返回 `{count, results}`，47 项测试复跑通过。
- 已知的"viewer 按钮禁用而非隐藏"为前端既有设计，后端 403 已由 V55 覆盖，按功能通过处理。

### 3.3 阶段三（V64–V84）

| 验收项 | 结果 |
|---|---|
| `manage.py test imports` | **36 项全部通过** |
| `manage.py test`（全量回归） | **98 项全部通过** |
| `manage.py check` | 0 issues |
| 真实 HTTP 验收 V64–V84 | **26 / 26 通过**（模板、dry_run、部分成功、全部非法、锁定、权限、幂等、编码、CSV 扩展名、六类实体） |
| 浏览器 V82 | qa 验收账号：dry_run 显示 总行数 3 / 合法 2 / 非法 1 / 已入库 0；正式导入提示「成功 2 行，跳过 1 行」，卡片 已入库 2 / 已跳过 1 |
| 浏览器 V83 | viewer 显示「当前为只读账号（viewer），无法执行导入操作。」；选择文件、校验、确认导入均禁用；下载模板可用 |
| V84 回归 | `npm run build` 成功；阶段一/二测试全部复跑通过 |

- 实现要点：`imports` app；仅 CSV（`.xlsx` → 400 `UNSUPPORTED_FORMAT`）；跨实体引用用业务编号；重复导入追加；锁版本返回 409 `DATA_VERSION_LOCKED`；幂等摘要改用文件 SHA256。
- 验收产生的临时数据版本、临时账号与样例 CSV 已全部清理，演示数据未受影响。

### 3.4 阶段四（V85–V108）

| 验收项 | 结果 |
|---|---|
| `manage.py test simulation` | **35 项全部通过**（V85–V103 全覆盖） |
| `manage.py test`（全量回归） | **133 项全部通过** |
| `manage.py check` | 0 issues |
| 真实 HTTP 验收 V85–V108 | **20 / 20 通过**（生成、锁定、权限、幂等、详情、规则默认值、top10、manual、错误码、预览不落库、viewer 只读） |
| V108 性能 | 300 考生生成耗时 **0.65s**，choices=3349 |
| V104 浏览器 | 预览梯度 `653.7 / 613.7 / 573.7 / 533.7 / 493.7 / 492`，截取名次 k=6，保存成功 |
| V105 浏览器 | 生成成功：考生 60、计划 12、志愿 371；结果卡片计数正确 |
| V106 浏览器 | viewer 在生成页、规则参数页写按钮均禁用，预览仍可用，无 4xx/5xx |
| V61/V84 类构建回归 | `npm run build` 成功（仅既有 chunk>500kB 警告） |

- 实现要点：新增 `simulation` app（`DataGeneration` + `RuleConfig`）；生成严格按 `Choice → Qualification → Student → Plan → HighSchool → JuniorSchool` 清空后重建，同 seed 可复现；每校总计划 = `quota_per_junior × 初中数 × 2`，三批校自招 `int(总计划×10%)`，名额分配每初中一条计划，余量归三批统招，四批校总计划全部计入四批统招。
- 规则默认 `L=492 / top10_percent / Δ=40`；未保存时 GET 实时计算不落库；`k=ceil(N×10%)` 且至少 1，按总分降序 + `tie_break_no` 升序取第 k 名分数为 G₁，梯度线从 G₁ 每次减 Δ，末位补 L。
- 错误码：无考生 → 422 `G1_NO_STUDENTS`；`L<0`、`Δ<=0`、manual 缺 G₁ 或低于 L、top10 算出的 G₁<L → 422 `TIER_LINE_INVALID`；锁定写 409 `DATA_VERSION_LOCKED`；缺幂等键 400。
- 修复记录：`resolve_rule_values` 返回体曾漏 `city_control_line` / `tier_gap`，导致前端"已保存规则"中 L、Δ 显示 `—`；补齐后 35 项测试复跑通过，浏览器复验显示 `Δ=40、L=492`。
- 验收产生的临时数据版本、临时账号（operator/viewer 各一）已全部删除，演示库未污染。

### 3.5 阶段五（V109–V145）

| 验收项 | 结果 |
|---|---|
| `manage.py test runs` | **72 项全部通过**（生命周期、预检、算法、余额、结转、取消、并发、可复现、报表） |
| `manage.py test`（全量回归） | **205 项全部通过**（139.7s） |
| `manage.py check` | 0 issues |
| 真实 HTTP 验收 V109–V145 | **44 / 44 通过**（匿名 401、创建/重复创建、viewer 403、列表/详情/404、预检、乱序/重复批/并发 409、202+轮询、自动锁定、锁定后写 409、终态 succeeded、余额/结转/事件/对账、锁定版本再建运行、取消与结果保留、错误体字段、ORM 不变量审计） |
| V141 性能 | 300 考生 `batch=all` 耗时约 **2.3s**，录取 292 人，事件 3343 条 |
| V138 浏览器 | operator：新建运行可用（locked 版本不阻断）→ 预检通过 → 按批执行 → 进度轮询实时更新 → 运行中取消按钮可用 → ready 后批次自动切到第 2 批 |
| V140 浏览器 | viewer：运行列表「新建运行」禁用、详情页预检/执行/取消全部禁用，只读提示可见（接口 403 已由 HTTP 验收覆盖） |
| V139 门禁 | 预检失败阻断执行已由 `RunExecutionApiTest`/HTTP 验收覆盖；对账 `passed=false` 阻断结果页已在阶段六复验通过（篡改余额 → 结果页阻断且不请求结果接口，恢复后放行） |
| 构建 | `npm run build` 成功（仅既有 chunk>500kB 警告） |

- 实现要点：新增 `runs` app（Run/RunBatch/PlanBalance/TransferRecord/EventLog/AdmissionResult/ChoiceOutcome）；`Report` 类结果不落独立表，预检报告存 `Run.precheck_report`，对账按需实时计算。
- 执行模型：创建运行冻结规则快照；`execute` 先复跑预检，202 后由 `threading` 后台线程逐批事务执行；取消为协作式（排队立即 cancelled，执行中置 `cancel_requested` 并在批次/梯度/志愿轮次边界停止）；4 批完成置 `succeeded`。
- 算法要点：批次 1 按资格 `exam_rank`；批次 2 按“高中+初中”名额、校内竞争；批次 3/4 先梯度后志愿轮次、同梯度按总分降序 + `tie_break_no` 升序；批次 1 逐高中剩余、批次 2 按高中汇总剩余一次性结转至第三批（同时增 `transferred_in` 与 `remaining`），第四批不接收结转。
- 修复记录：`_apply_transfers` 曾只加 `transferred_in` 未加 `remaining`，导致第三批可用名额与余额等式不成立；修复后 72 项测试通过，全流程录取数修正为 8 人。
- 验收产生的临时数据版本、临时账号（qa-runs-*、qa-ui-*）与临时脚本已全部删除，演示库未污染。

### 3.6 阶段六（V146–V175）

| 验收项 | 结果 |
|---|---|
| `manage.py test results` | **45 项全部通过**（权限、终态、学生/计划/初中名额、统计、导出、对比、运行隔离、枚举） |
| `manage.py test`（全量回归） | **250 项全部通过**（阶段一~五 205 项 + results 45 项；catalog 枚举断言同步补齐 `reason_code`） |
| `manage.py check` | 0 issues |
| 真实 HTTP 验收 V146–V157、V162–V170、V173、V174 | **46 / 46 通过**（匿名 401、viewer 只读、未终态 409 `RUN_NOT_FINISHED`、学生筛选/排序、详情 reason_code、计划筛选/详情分页、初中名额、统计四块、四类 CSV、`format=xlsx` 400、跨版本 409 `RUN_NOT_COMPARABLE`、参数校验 400） |
| V139 复验 | 篡改 `PlanBalance.remaining_quota` → 对账 `passed=false`（`BALANCE_EQUATION` 未通过）→ 前端结果页阻断且未请求结果接口；恢复数据 → `passed=true` 放行 |
| 浏览器 V158–V161 | 考生结果页 4 行、状态筛选 3 行、详情抽屉含志愿表与原因文案；计划结果页 5 条、`has_remaining` 3 条、计划详情最低分 610 与录取名单；初中名额页名额明细正常 |
| 浏览器 V171 / V172 | 统计页概览 4/3/1/5、四批明细、分布与最低分图正常；运行 15 ↔ 16 切换后页面按新运行重新请求（`router-view` 以 `fullPath` 为 key） |
| 浏览器对比页 | 基准 15 ↔ 对比 16，考生维度返回“有差异”与志愿差异明细（录取 → 未轮到） |
| 构建 | `npm run build` 成功（仅既有 chunk>500kB 警告） |

- 实现要点：新增只读 `results` app（无模型、无迁移），复用 `ApiError`、`StandardPagination`、`IsAuthenticated`；仅终态运行可查，其余 409 `RUN_NOT_FINISHED`；`reason_code` 文案与枚举由 `results/constants.py` 单一维护并补入 `/api/meta/enums/`。
- 口径：`completion_rate = 录取数 / Σ(initial_quota + transferred_in)`，0～1 四位小数；分数分布按 `run.rules` 的 `city_control_line` 与 `tier_lines` 升序分段（等于梯度线归高段）；CSV 分数统一保留一位小数并带 UTF-8 BOM；跨数据版本对比 409。
- 修复记录：DRF 会把 `?format=` 当渲染器后缀直接 404，导出视图覆写 `perform_content_negotiation` 后 `format=xlsx` 才能按契约返回 400 `UNSUPPORTED_FORMAT`；`catalog` 枚举断言的键集合补齐 `reason_code`。
- 验收产生的临时数据版本、临时账号（`_accept6`）与临时脚本均已删除，演示库未污染。

### 3.7 阶段七（V176–V185）

| 验收项 | 结果 |
|---|---|
| V176 启动说明 | `项目启动说明.txt` 补四份 md 索引、`DB_PASSWORD` / `DJANGO_SECRET_KEY` 环境变量要求、`seed_demo_data` 步骤、results 接口速览与单进程约束；账号表仅用户名+角色 |
| V177 契约升版 | `接口契约草案.md` 升 v1.2：回填 D1（`page_size` 200 / 仅 `{count,results}`）、D2（手动锁定接口）、D4（draft 删除级联）；新增 §7.7 偏差附录（D5、D7–D17）；版本记录留痕 |
| V178 全量回归 | `manage.py check` 0 issues；`manage.py test` **254 项全部通过**（250 项既有 + D4 级联删除 1 项 + seed 命令 3 项） |
| V179 前端构建 | `npm run build` 成功（仅既有 chunk>500kB 警告）；`dist/` 未入库 |
| V180 端到端演示 | 真实 HTTP 全链路通过：登录 → 建版本 → 生成 → 规则 → 预检 → 执行 → 结果/统计 → CSV → 第二次运行 → 运行对比；脚本输出 `E2E_ALL_PASS`，清理输出 `CLEANED` |
| V181 安全检索 | `git grep` 检索密码、`django-insecure`、`SECRET_KEY='...'` 无命中；日志无敏感信息 |
| V182 数据库密码 | `settings.py` 的 `DB_PASSWORD` 改为仅读环境变量、默认空串；`SECRET_KEY` 读 `DJANGO_SECRET_KEY`，默认仅开发占位值 |
| V183 迁移可重建 | 新建临时空库 `gz_admission_migrate_check` → `migrate` 全部 app 成功 → 删库；`seed_demo_data` 重复执行幂等（120 考生 / 26 计划 / 64 资格 / 1131 志愿） |
| V184 文档一致性 | `progress.md` / `plan.md` / `project.md` 与实现状态同步；契约与偏差处置一致 |
| V185 交付清单 | 新建 [README.md](./README.md)，汇总代码、文档、演示数据、账号、启动方式、验收摘要与约束 |

- 实现要点：新增 `catalog/management/commands/seed_demo_data.py`（复用 `generate_data` 与 `resolve_rule_values`，固定 seed=20261201，幂等，锁定版本拒绝执行）及 `tests_seed.py` 3 项测试。
- D4 修复：`DataVersionDetailView.perform_destroy` 先按 `Choice → Qualification → Student → Plan → HighSchool → JuniorSchool → RuleConfig → DataGeneration → ImportJob` 顺序清空子数据，再删版本；新增 `test_delete_draft_version_cascades_data`。
- 数据清理（经负责人确认）：删除本次会话遗留的 `v20261210-01/02/03`（locked，6 条运行）与阶段二验收遗留的 `v20261202-02/-03`，随后用 `seed_demo_data` 重建 `v-demo-seed`；库内仅保留 admin/operator/viewer 三个账号与演示版本。
- 临时脚本 `backend/_stage7_e2e.py` 与日志 `_stage7_baseline.log`、`_stage7_full.log` 已删除；未执行 git 提交。

---

## 4. 演示数据与账号（截止 2026-12-10 验收）

### 4.1 数据版本

| 版本号 | 状态 | 高中 | 初中 | 考生 | 计划 | 志愿 |
|---|---|---|---|---|---|---|
| `v-demo-seed` | draft | 6 | 4 | 120 | 26 | 1131 |

- `v-demo-seed` 由 `manage.py seed_demo_data` 生成，固定 seed=20261201，可重复执行（幂等）；删除后重新执行即可复现同一份数据。
- 历史验收数据（`v20261202-02/-03`）与本次会话遗留的临时版本/运行已在阶段七经负责人确认后清理。

### 4.2 账号（只记用户名与角色，**任何文档/仓库/日志都不得出现密码**）

| 用户名 | 角色 | 说明 |
|---|---|---|
| `admin` | operator（同时为超级用户） | 用于 Django Admin 与写操作验证 |
| `operator` | operator | 写 + 运行 |
| `viewer` | viewer | 只读 |

- 数据库连接信息、账号密码只保存在本机（`.env` / 本地记忆），`.gitignore` 已覆盖 `.env*`。
- 数据库密码已改为仅读环境变量 `DB_PASSWORD`（默认空串），`DJANGO_SECRET_KEY` 同理；偏差 D5 已关闭。

---

## 5. 已知偏差与遗留问题

详细条目与处置结论见 [project.md](./project.md)「已知偏差 D1–D17」。阶段七收尾后的状态：

| 编号 | 摘要 | 当前处置 |
|---|---|---|
| D1 | `page_size` 上限实现为 200，契约原写 100 | 已回填契约 v1.2，以 200 为准 |
| D2 | 列表响应无 `next`/`previous` | 已回填契约 v1.2，以 `{count, results}` 为准 |
| D3 | 额外提供手动 `lock` 动作 | 保留，契约 §0.8 已补充 |
| D4 | 删除 draft 版本会级联删六类数据 | 已修实现：视图按依赖顺序清子表后删版本（含测试）；契约 §2.1 已补 |
| D5 | `settings.py` 数据库密码本地兜底 | **已关闭**：仅读环境变量 `DB_PASSWORD`，默认空串 |
| D6 | 幂等基于 LocMem，重启/多进程失效 | 课程演示可接受，已在 README 与契约附录记录 |
| D7 | 契约早期版本与实现的其他细节差异 | 已登记契约 §7.7 偏差附录，逐条不隐藏 |
| D8 | 导入对锁定版本返回 `DATA_VERSION_LOCKED`，阶段二普通写返回 `CONFLICT` | 已登记契约附录，口径按实现 |
| D9 | 契约允许 xlsx/csv，本期仅 CSV | 已登记契约附录；`.xlsx` 返回 400 `UNSUPPORTED_FORMAT` |
| D10 | `dry_run` 下 `imported+skipped=total` 不成立 | 已登记契约附录，以 V67/V68 口径为准 |
| D11 | 生成结果 `counts` 多返回 `qualifications` | 已回填契约 v1.2 示例 |
| D12 | 规则未保存时 GET 返回实时默认值且 `id=null` | 已登记契约附录，属有意设计 |
| D13 | 规则参数错误码统一为 `TIER_LINE_INVALID` / `G1_NO_STUDENTS` | 已回填契约 v1.2 |
| D14 | 已锁定版本允许新建运行（锁定只禁改基础数据） | 已登记契约附录，按阶段五拍板执行 |
| D15 | 进程内线程异步执行，仅单进程 `runserver` 有效 | 已在启动说明与 README 注明部署约束 |
| D16 | 结果域 `ordering` 采用白名单 | 已回填契约 v1.2 |
| D17 | 对比页按主键数字输入 `student_id`/`plan_id` | 已登记契约附录，按阶段六确认口径保留 |

---

## 6. 交付与维护清单

1. 交付内容与启动方式见 [README.md](./README.md)；首次接手先读 README，再读本文件。
2. 每次启动前设置 `DB_PASSWORD`（PowerShell：`$env:DB_PASSWORD = "..."`），否则数据库连接失败；`DJANGO_SECRET_KEY` 正式部署必须设置。
3. 演示数据丢失或需要重置时，执行 `manage.py seed_demo_data`（幂等，固定 seed=20261201）。
4. 修改代码后回归：`manage.py check` + `manage.py test`（254 项）+ `npm run build`。
5. 投档执行必须单进程 `runserver`；不要用多 worker 部署。
6. git 提交与推送由负责人执行；当前工作区改动尚未提交。

---

## 7. 更新记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-12-03 | v1.0 | 首次建立：记录阶段一、二已完成，阶段三待开工 |
| 2026-12-03 | v1.1 | 阶段三完成：CSV 导入、模板、dry_run、部分成功、导入记录查询；补充 V64–V84 证据与 D8–D10 |
| 2026-12-08 | v1.2 | 阶段四完成：新增 `simulation` app、四批数据生成、规则参数与梯度预览；35 项 simulation 测试 / 133 项全量 / HTTP 20-20 / V108 0.65s / 浏览器 V104–V106 通过；补充 D11–D13，下一步改为阶段五 |
| 2026-12-08 | v1.3 | 阶段五完成：新增 `runs` app 与四批投档算法；72 项 runs 测试 / 205 项全量 / HTTP 44-44 / V141 2.3s / 浏览器 V138、V140 通过；补充 D14（锁定版本可新建运行）、D15（线程执行为单进程约束），下一步改为阶段六 |
| 2026-12-10 | v1.4 | 阶段六完成：新增只读 `results` app（学生/计划/初中名额/统计/CSV 导出/运行对比）；45 项 results 测试 / 250 项全量 / HTTP 46-46 / 浏览器 V158–V161、V171、V172、对比页通过；V139 对账门禁复验通过；补充 D16、D17，下一步改为阶段七 |
| 2026-12-10 | v1.5 | 阶段七完成：契约升 v1.2（回填 D1/D2/D4 + §7.7 附录）；`SECRET_KEY`/`DB_PASSWORD` 环境变量化；新增 `seed_demo_data` 命令与 3 项测试；修复 D4 级联删除；254 项测试 / `check` 0 issues / `npm run build` 成功 / 空库迁移成功 / HTTP 全链路通过；清理全部历史测试版本并重建 `v-demo-seed`；新建 `README.md`，临时脚本与日志已删除 |
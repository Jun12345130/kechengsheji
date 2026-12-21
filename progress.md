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
| 快照日期 | 2026-12-21 |
| 当前阶段 | **阶段一~十全部完成；V1–V214 全部通过（其中 V200–V202 为阶段八后的维护补丁：D21 残留、招生计划年份口径收敛、界面去主键化；V203–V208 为阶段九五角色权限与审批流程；V209–V214 为阶段十界面最小权限/运行清理/viewer 脱敏/admin 约束），项目进入交付维护** |
| 已完成验收编号 | 阶段一 `V1–V28`、阶段二 `V29–V63`、阶段三 `V64–V84`、阶段四 `V85–V108`、阶段五 `V109–V145`、阶段六 `V146–V175`、阶段七 `V176–V185`、阶段八 `V186–V202`（含维护补丁 `V200`、`V201`、`V202`）、阶段九 `V203–V208`、阶段十 `V209–V214`（全部通过） |
| 未开工验收编号 | 无 |
| 后端 | Django 5.2.19 + DRF；`catalog`、`imports`、`simulation`、`runs`、`results` 五个 app，`results` 为只读聚合无迁移；导入仅支持 CSV；演示数据命令 `seed_demo_data`（通用）与 `seed_case_data`（滑档案例） |
| 前端 | Vue 3 + Vite，14 条路由；投档运行与结果五页均已联调，`npm run build` 通过 |
| 数据库 | MySQL 8 `gz_admission`，**数据不入库**：每个环境自行执行 `migrate` + 生成命令初始化，版本清单与主键 `id` 因环境而异（见 §4.1）；可复现的数据集只有 `seed_demo_data`（`v-demo-seed`）与 `seed_case_data`（`vcase-before` / `vcase-after`）两条命令 |
| 合并 main 后的落库 | 合并远端 main（五角色权限等）后：迁移 `catalog.0003/0004`、`runs.0002`、`simulation.0002` 已 `migrate` 应用（`showmigrations` 全 `[X]`；`makemigrations --check` → No changes detected，无遗漏变更）；`setup_roles` 同步五角色账号（旧 `operator` 并入 `run_manager`、新增 `data_admin` / `rule_manager`，清理遗留超级用户与旧 `operator` 组） |
| 服务端口 | 后端 8000，前端 5173（Vite 监听 `::1`，用 `http://localhost:5173/` 访问；代理 `/api` → `127.0.0.1:8000`） |
| 阻断项 | 无。交付内容见 [README.md](./README.md)；滑档案例操作见 [滑档案例答辩卡片.txt](./滑档案例答辩卡片.txt) |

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
| 八 | 同源派生版本跨版本对比 + 滑档案例数据 | V186–V202 | ✅ 已完成 |
| 九 | 五角色权限与审批流程（冻结/解冻、规则审批、成绩审计、版本治理） | V203–V208 | ✅ 已完成 |
| 十 | 界面最小权限、运行清理、viewer 脱敏、admin 后台只读约束 | V209–V214 | ✅ 已完成 |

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
| 浏览器 V171 / V172 | 统计页概览 4/3/1/5、四批明细、分布与最低分图正常；切换运行后页面按新运行重新请求（`router-view` 以 `fullPath` 为 key） |
| 浏览器对比页 | 基准运行 ↔ 对比运行，考生维度返回“有差异”与志愿差异明细（录取 → 未轮到） |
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

### 3.8 阶段八（V186–V202）

| 验收项 | 结果 |
|---|---|
| V186 迁移 | `catalog.DataVersion` 增 `lineage_root`（自引用 SET_NULL，`db_index`）与 `source_version`（自引用 SET_NULL）；迁移 `catalog/0002_dataversion_lineage_root_dataversion_source_version.py` 生成并在真实库 `migrate` 成功 |
| V187 复制血缘 | `DataVersionCloneView` 写入 `source_version=被复制版本`、`lineage_root=被复制版本.lineage_root or 被复制版本`；序列化器输出 `source_version_id/no`、`lineage_root_id/no`、`is_derived`；二次复制仍属同一血缘根（`test_second_generation_keeps_same_root`） |
| V188 复制规则参数 | `_copy_basic_data` 末尾补复制 `RuleConfig`（原实现漏复制，导致派生版本运行退化到默认梯度线）；`test_clone_copies_rule_config` 断言三项参数一致 |
| V189 派生版本只读 | 新增 `DERIVED_WRITE_ALLOWED_MODELS=(Choice,)` 与 `ensure_model_writable`；高中/初中/考生/招生计划/自主招生资格五类写接口 409 `DERIVED_VERSION_READ_ONLY`（detail 带 `data_version_id`/`source_version_id`/`action`）；`imports` 与 `simulation` 数据生成同样拒绝 |
| V190 派生版本可写 | 派生版本内志愿 POST 201 / PATCH 200 / DELETE 204；`RuleConfig` PUT 200 并落库 |
| V191 对比准入 | `build_diff` 以 `same_lineage` 替代 `data_version_id` 相等校验；非同源 409 `RUN_NOT_COMPARABLE`，文案“两次运行的数据版本无血缘关系，无法对比”；同版本对比行为不变 |
| V192 业务键对齐 | 考生按 `student_no`、计划按 `(year, 高中 code, batch, category, 初中 code)`、志愿按 `(batch, order_no)` 对齐；`_admission_business_key` 判 `changed`；计划业务键重复取 `id` 最小并返回 `warnings`；考生比对新增 `other_student_id`、两侧 `data_version_id`、`*_choice_present`、两侧高中名 |
| V193 案例数据 | 新增 `seed_case_data`：2 初中 / 4 高中 / 12 考生 / 6 计划 / 14 志愿 / 1 资格 / 1 对同源版本（`vcase-before`、`vcase-after`）；重复执行报 `CommandError`，`--reset` 可重建且规模一致 |
| V194 回归 | `manage.py check` 0 issues；`manage.py test` **281 项全部通过**（既有 254 项 + 新增 27 项：`catalog/tests_derived.py` 9 项、`catalog/tests_case.py` 6 项、`results/tests_cross_version.py` 12 项） |
| V195 演示可复现 | 临时端到端脚本（登录→生成案例→双版本运行→对比→断言）跑通：调整前 9 人录取、A002 滑档；调整后 A002 录取、A001 滑档，其余不变；同源校验 `lineage_id` 一致；脚本用后已删除。前端对比页只列同源运行并显示两侧版本号。收尾用 DRF 客户端对真实库只读复验：A001 `admitted→not_admitted`、A002 `not_admitted→admitted`（志愿 (3,1)/(3,2) 呈两侧一方缺失）、A003 无差异；计划 CH01 第三批 `admitted_count=3 / min=660 / changed=false`；对非同源（无关）版本的运行 409 `RUN_NOT_COMPARABLE`「两次运行的数据版本无血缘关系，无法对比」；同版本对比仍 200 |
| V196 对比页选对象 | `CompareView.vue` 改为下拉：考生按 `student_no`/姓名（label `A001 · 甲（690 分）`），计划按“高中+批次+类别”并支持批次过滤；数据取自基准运行的数据版本（`GET /api/students/`、`GET /api/plans/?data_version_id=`，`page_size=200`）；切换对象类型或对象后自动清空旧结果；结果头显示所选对象 label；提交仍传主键 `student_id`/`plan_id`，后端与接口契约不变 |
| V197 收尾回归 | `npm run build` 成功（✓ built）；契约升 v1.4（§4.7 补前端选择方式、D17 标为已修复、版本记录留痕）；README、`项目启动说明.txt`、`滑档案例答辩卡片.txt` 统一改为“按编号/姓名下拉选择”；`plan.md` 阶段八区间更新为 V186–V197 |
| V198 列表可读性 | `ChoiceSerializer` / `QualificationSerializer` 增只读 `student_no`、`student_name`、`high_school_name`（写入忽略）；`ChoiceListView/DetailView` 补 `select_related('student','high_school','plan')`、`QualificationListView/DetailView` 补 `select_related('student','high_school')` 避免 N+1；志愿页列改为 `ID / 考生编号 / 考生姓名 / 批次 / 志愿序号 / 高中 / 计划 ID`，自主招生资格页列改为 `ID / 考生编号 / 考生姓名 / 高中 / 资格状态 / 考核排名 / 备注`，关键字占位改为“考生编号、姓名或备注”；考生页与招生计划页原本已输出 `junior_school_name` / `high_school_name`，无需改动；`manage.py test` 283 项通过（新增 2 项展示字段断言）、`check` 0 issues、`npm run build` 成功；契约升 v1.5 |
| V199 版本过滤修复 | 现象：顶部选 `vcase-before`，志愿列表却显示 `vcase-after` 的行（行主键与招生计划都属于另一版本），误判为“案例数据/算法有误”。根因：`BaseDataView` 列表请求未带 `data_version_id`，后端 `read_version` 回退最新版本（= `vcase-after`）；写入也只有招生计划带版本。修复：`initialFilters` 增 `data_version_id`，版本切换 watch 同步 filters 并 `load({resetPage:true})`；六类写入统一带 `app.currentDataVersionId` 并在未选版本时提示；未选版本的告警条改为全实体通用。修复后 `vcase-before` 的乙 A002 = 第三批第 2 志愿，`vcase-after` = 第 1 志愿，与对比页一致；`npm run build` 成功；契约升 v1.6（§2.0 版本参数必传），`project.md` 新增 D21 |
| V200 版本参数补齐（D21 残留） | 现象：顶栏选中某版本后，在「基础数据」任意一页点“重置”，列表变成“最新版本”的行（后端 `read_version` 在未传 `data_version_id` 时回退 `order_by('-id').first()`）。根因：`BaseDataView.handleReset()` 把整个 `filters` 清空成 `''`，`data_version_id` 一起被清掉；`usePagedList.load()` 与 `http.js` 的 `paramsSerializer` 都会丢弃空值，于是请求不带版本。连带排查出同类漏传版本入口 4 处：`BaseDataView.searchStudents()` 远程搜考生、`DashboardView` 考生/招生计划统计卡、`RunDetailView`/`ResultsJuniorView` 的高中/初中下拉、`ResultsPlansView` 高中筛选（此前根本未调 `loadOptions`，硬刷新为空、跨页面是上一版本残留）。修复：重置后回填 `filters.data_version_id = app.currentDataVersionId || ''`（六类基础数据页共用）；远程搜考生带版本；总览统计按顶栏所选版本并在切版本/刷新后重算（卡片标注统计范围）；运行域页面统一按 `run.data_version_id` 取 `meta.options`；`npm run build` 成功（✓ built in 49.79s）；`manage.py check` 0 issues、`manage.py test` 283 项全 OK（后端未改代码）；真实库 + 浏览器实测（临时 operator 账号，测后已删）：顶栏选 `vcase-before` 后考生页点“重置”仍为该版本的 12 条、首行 `A006 己 案例初中一 720`（对照：不带 `data_version_id` 的同一请求回退到 `id` 最大的版本，返回 120 条）；志愿页 14→14 条；筛选 `A002`（1 条）后点“重置”回到 12 条且关键字清空；总览统计显示该版本的 考生 12 / 招生计划 6 并标注版本号；运行详情与计划结果的“高中”下拉、初中名额的“选择初中”下拉均为该运行所属版本的对象（用最新版本的主键查初中名额返回 404、按高中筛余额为 0 条，换成本运行版本的主键即 200 / 1 条）；契约升 v1.7（§2.0 补“重置不得清版本、运行域页面以 `run.data_version_id` 为准”），`project.md` 增 D22 |
| V201 招生计划年份口径收敛 | 前端：招生计划页去掉「年份」筛选框与弹窗「招生年份」输入框（`baseEntities.js`），保存时自动带入数据版本年份（`app.currentDataVersion.year`，版本信息未加载时提示重试）；后端：`PlanSerializer.validate` 增加校验——写入的 `year` 与所属数据版本年份不一致返回 400 `VALIDATION_ERROR`（`field_errors.year`）；`imports/validators.validate_plans` 对 `year` ≠ 版本年份的行判为不合法（`YEAR_MISMATCH`）；新增后端测试 3 项；契约 §2.5 补口径、升 v1.8 |
| V202 界面去主键化（业务键展示） | 后端：`ChoiceSerializer` 增只读 `plan_category` / `plan_junior_school_id` / `plan_junior_school_name`（`ChoiceListView/DetailView` 补 `plan__junior_school` 预取）；`PlanSerializer` 增同版本计划业务键查重（重复 400，`field_errors.high_school_id`）；`MetaOptionsView` 计划选项增 `label`（`第N批 · 类别 · 高中[ · 第二批初中]`）/ `category` / `junior_school_id` / `junior_school_name`；`build_stats` 的 `min_score_by_plan` 增 `category` / `junior_school_name`。前端：高中/初中/招生计划/自主招生资格/志愿列表去掉 `ID` 列，排序选项「ID 升序/降序」改「录入顺序/录入倒序」；志愿页 `计划 ID` 列改「计划」业务键列，点击跳招生计划页并自动套用 批次/高中/类别/第二批初中 筛选（`BaseDataView` 支持从 URL query 取初值，取用后清掉地址栏查询串）；计划结果/初中名额/考生结果详情不再显示计划 ID；统计图标签改 `高中 · 第N批[ · 初中]`；预检问题表的对象/考生 ID 与运行相关 ID 保留（排错定位用）。新增测试 3 项（计划业务键重复 2 项、志愿展示字段与名额分配初中 1 项，均为后端）；契约升 v1.9 |

- 实现要点：`results/services.py` 删除 `_admission_key`，新增 `_plan_business_key` / `_admission_business_key` / `_align_student` / `_align_plan`；`build_diff` 首行做血缘准入。
- 前端：`CompareView.vue` 下拉按同源过滤、显示版本号与“同版本/跨版本同源”标签、志愿差异新增两侧高中列、计划模式展示 `warnings`；对比对象改为按考生编号/姓名、计划（高中+批次+类别）下拉选择，不再手填主键；`DataVersionsView.vue` 新增“来源”列（派生标签 + 来源版本号）与“派生版本仅允许改志愿与规则参数”提示；`VersionBar.vue` 全局版本栏在选中派生版本时显示“派生自 xxx”标签并悬浮说明只读范围；`RunDetailView.vue` 补 `DERIVED_VERSION_READ_ONLY` 中文文案。
- 案例数据实测（`vcase-before`）：A001 甲 690 第三批 CH02 录取；A002 乙 698 第三批滑档；A003 丙 665 第四批 CH04；A006 己 720 / A007 庚 719 第四批 CH03；A008 辛 第 2 批（名额分配）；A009 壬 600 录取；A010 癸 599 未录取；A011 子 650 自主招生未录取；A012 丑 660 第三批；结转 CH01 1→3 各 1 个名额。`vcase-after` 仅 A002 改投第三批第一志愿，A002 录取、A001 滑档。
- 未执行 git 提交。

---

### 3.9 阶段九（V203–V208，五角色权限与审批流程，2026-12-21）

| 验收项 | 结果 |
|---|---|
| V203 权限体系 | 五角色组（`admin` / `data_admin` / `rule_manager` / `run_manager` / `viewer`）；`accounts/permissions.py` 定义角色优先级（`admin > run_manager > rule_manager > data_admin > viewer`，`is_superuser` 未分组按 `admin`）与全部权限类；`IsOperator` 仅作兼容别名；`manage.py setup_roles` 创建/同步五账号五组（旧 `operator` 改名 `run_manager`）；`/api/auth/login`、`/api/auth/me` 返回 `role` / `role_label` / `permissions` |
| V204 数据冻结 | `DataVersion` 增 `data_frozen` / `data_frozen_at` / `data_frozen_by` / `freeze_note` / `pending_unfreeze` 等（迁移 `catalog.0003/0004`），新增 `UnfreezeRequest`、`StudentChangeLog`；冻结 → 申请解冻 → 审批闭环（`POST /api/data-versions/{id}/freeze/`、`.../unfreeze-requests/`、`POST /api/unfreeze-requests/{id}/review/`、`GET /api/unfreeze-requests/`）；冻结期间写基础数据/导入/生成/执行 `409 DATA_FROZEN`；创建或执行运行未冻结 `409 DATA_NOT_FROZEN`；手动锁定同时置 `data_frozen=true` |
| V205 规则审批 | `RuleConfig` 增 `approval_status` / `has_approved` / `pending_*` 及 `RuleChangeLog`（迁移 `simulation.0002`）；`PUT /api/rule-configs/current/`：admin 直接生效、rule_manager 只写待审批值；`POST /api/rule-configs/review/`、`GET /api/rule-configs/logs/`；待审批/无生效规则创建运行分别 `409 RULE_PENDING_APPROVAL` / `409 RULE_NOT_APPROVED` |
| V206 成绩审计 | 修改 `total_score` / `tie_break_no` / `is_public_eligible` 与删除考生必须带 `change_reason`；页面修改与 CSV 导入写 `StudentChangeLog`；`GET /api/students/{id}/history/`（admin / data_admin / viewer 可读）；记录不可删改 |
| V207 版本治理 | 锁定 / 删除仅 admin；data_admin 可新建 / 复制草稿、冻结、申请解冻；rule_manager 只拿到精简版本列表（版本详情/计数 403） |
| V208 全量回归 | 阶段九收尾时全量 302 项测试通过；`manage.py check` 0 issues；`npm run build` 成功；五账号真实 HTTP 冒烟通过 |

### 3.10 阶段十（V209–V214，界面最小权限 + 运行清理 + viewer 脱敏 + admin 约束，2026-12-21）

| 验收项 | 结果 |
|---|---|
| V209 界面最小权限 | 前端按 `session.can(...)` 裁剪菜单 / 按钮 / 表单：预检/执行/取消、基础数据新增/编辑/删除、数据导入上传、数据生成表单、规则编辑表单在无权限角色下不渲染；运行列表「新建运行」仅 `run_manager` / `admin`，删除入口仅 `admin` |
| V210 运行清理 | `runs.RunDeletionLog`（迁移 `runs.0002`）；`DELETE /api/runs/{id}/`（仅 admin、仅终态、必填 `reason`；非终态 `409 RUN_NOT_DELETABLE`）；`GET /api/runs/deletion-logs/`（仅 admin）；RunsView 增加终态运行删除入口与“运行删除记录”表 |
| V211 viewer 脱敏 | `core/masking.py`；考生 / 资格 / 志愿 / 修改历史 / 运行事件 / 结果列表详情 / 计划 / 对比 / 学生 CSV 导出对 viewer 统一脱敏（姓名保留首字 + `**`；考生号保留前 4 后 2、中间 `****`） |
| V212 admin 约束 | `results` 接口先校验运行 `succeeded` 并实时 5 项对账，未通过 `409 RECONCILIATION_NOT_PASSED`（`detail.failed_checks`）；Django Admin 业务模型只读（`catalog` / `simulation` / `runs` / `imports`），账号与角色组可写 |
| V213 文档同步 | `五角色权限与审批流程说明.md`（增补 3.6–3.8、接口速查与验证记录）；契约回填五角色 / 权限矩阵 / 新接口并升 v2.0；`plan.md` 补阶段九/十（V203–V214）；README §5.3–5.4 |
| V214 全量回归 | 阶段十收尾时 316 项测试通过；合入 V200–V202 维护补丁后全量 322 项通过；`manage.py check` 0 issues、`npm run build` 成功；五账号真实 HTTP 冒烟通过 |

- 实现要点：权限由 Django Group 承载，组名即角色名；`permissions_for_role` 生成前端布尔集合，唯一事实来源仍是服务端角色判断；越权 403 `PERMISSION_DENIED`。

---

## 4. 演示数据与账号（截止 2026-12-15 验收）

### 4.1 数据版本

> **数据不入库（重要）**：仓库只包含代码、迁移与数据生成命令，**不包含任何业务数据**。数据库 `gz_admission` 由每个环境自行初始化（`migrate` + 生成命令 + 导入 / 数据生成），**各环境的版本清单、数据行数、主键 `id` 均可能不同，本节不记录某一台机器上的库内现状**；账号同样不入库，见 §4.2。

可复现的数据集（每个环境执行命令即可得到内容一致的数据；主键 `id` 仍因环境而异）：

| 版本号 | 生成命令 | 状态 | 高中 | 初中 | 考生 | 计划 | 志愿 | 用途 |
|---|---|---|---|---|---|---|---|---|
| `v-demo-seed` | `manage.py seed_demo_data` | draft | 6 | 4 | 120 | 26 | 1131 | 通用演示数据（固定 seed=20261201，幂等可重建） |
| `vcase-before` | `manage.py seed_case_data` | locked | 4 | 2 | 12 | 6 | 14 | 滑档案例「调整前」 |
| `vcase-after` | `manage.py seed_case_data` | locked | 4 | 2 | 12 | 6 | 14 | 滑档案例「调整后」（`vcase-before` 的派生版本） |

- `v-demo-seed` 由 `manage.py seed_demo_data` 生成，固定 seed=20261201，可重复执行（幂等）；重新执行即复现同一份数据（6 高中 / 4 初中 / 120 考生 / 26 计划 / 1131 志愿）。
- `vcase-before` / `vcase-after` 由 `manage.py seed_case_data` 生成，两者同源（`vcase-after.source_version = vcase-before`、血缘根相同），只有考生 A002 的志愿不同；重复执行会报错，加 `--reset` 才清空重建（会一并删除这两个版本上的运行记录）。
- 其它版本（验收过程中在「数据生成」或「数据导入」里产生的）只存在于该环境自己的库中：生成记录保存 `seed / scale / options`，相同参数可复现同一份内容，但**不随仓库分发**，本节不逐一列举。
- 历史清理记录（某次验收后删除的临时版本等）属于当时的操作日志，见 §7 更新记录，不代表其它环境的库内状态。

### 4.2 账号（只记用户名与角色，**任何文档/仓库/日志都不得出现密码**）

| 用户名 | 角色（组） | 说明 |
|---|---|---|
| `admin` | 超级管理员（同时为超级用户） | Django Admin + 全部功能 + 审批规则/解冻 + 锁定/删除版本 |
| `data_admin` | 数据管理员 | 基础数据增删改、CSV 导入、数据生成、创建/复制草稿版本、冻结版本、申请解冻 |
| `rule_manager` | 梯度/规则管理员 | 规则参数（提交审批）与精简版本列表 |
| `run_manager` | 投档管理员 | 创建运行、预检、执行、取消；查看基础数据、规则、结果与对比 |
| `viewer` | 只读管理员 | 全部只读 + CSV 导出；写操作 403 |

- 五个账号与分组由 `manage.py setup_roles` 创建/同步（旧 `operator` 账号会被改名为 `run_manager` 并保留密码）；账号本身不入库，各环境自行初始化；权限矩阵与审批流程见 `五角色权限与审批流程说明.md`。
- 数据库连接信息、账号密码只保存在本机（`.env` / 本地记忆），`.gitignore` 已覆盖 `.env*`。
- 数据库密码已改为仅读环境变量 `DB_PASSWORD`（默认空串），`DJANGO_SECRET_KEY` 同理；偏差 D5 已关闭。

---

## 5. 已知偏差与遗留问题

详细条目与处置结论见 [project.md](./project.md)「已知偏差 D1–D22」。阶段八收尾后的状态：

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
| D17 | 对比页按主键数字输入 `student_id`/`plan_id` | **已修复（V196）**：对比页改为按考生编号/姓名、计划（高中+批次+类别）下拉选择，提交仍传主键；接口契约不变（契约 v1.4 已记录） |
| D18 | 跨版本对比原先一律拒绝，任务书必做(5) 无法演示 | **已关闭（阶段八）**：改为“同源版本可跨版本对比”，非同源仍 409 `RUN_NOT_COMPARABLE`；契约 §4.7 与 D18 已回填 |
| D19 | 跨版本不再按主键对齐 | 已按业务键对齐；计划业务键重复取 `id` 最小 + `warnings` 提示，不新增唯一约束、不做数据清洗 |
| D20 | 契约 §2.1 列了 `locked_at`，序列化器未输出 | 历史遗留，未在阶段八修复（版本页“锁定时间”列为空），已登记契约 §7.7 D20 |
| D21 | 基础数据列表/写入不跟随所选版本 | **已修复（V199）**：列表与写入统一带所选版本、版本切换即重载；契约 §2.0 补版本参数必传；残留入口见 D22（V200 补修） |
| D22 | D21 残留：重置按钮等入口仍不传 `data_version_id` | **已修复（V200）**：重置回填顶栏所选版本；远程搜考生带版本；总览统计跟随所选版本；运行域下拉按 `run.data_version_id`；契约升 v1.7 |

---

## 6. 交付与维护清单

1. 交付内容与启动方式见 [README.md](./README.md)；首次接手先读 README，再读本文件。
2. 每次启动前设置 `DB_PASSWORD`（PowerShell：`$env:DB_PASSWORD = "..."`），否则数据库连接失败；`DJANGO_SECRET_KEY` 正式部署必须设置。
3. 演示数据丢失或需要重置时，执行 `manage.py seed_demo_data`（幂等，固定 seed=20261201）；滑档案例数据用 `manage.py seed_case_data`（已存在则先 `--reset`）。数据不入库，版本清单随各环境数据库而定（见 §4.1）。
4. 修改代码后回归：`manage.py check` + `manage.py test`（322 项）+ `npm run build`。
5. 投档执行必须单进程 `runserver`；不要用多 worker 部署。
6. 派生版本只读：需要改基础数据请新建版本或重新生成，不要试图改派生版本。
7. git 提交与推送由负责人执行；当前工作区改动尚未提交。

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
| 2026-12-15 | v1.6 | 阶段八完成：`DataVersion` 增血缘字段（迁移 0002）、派生版本写白名单（五类 409 `DERIVED_VERSION_READ_ONLY`）、clone 补复制 `RuleConfig`、跨版本对比按同源准入 + 业务键对齐、新增 `seed_case_data` 滑档案例数据；契约升 v1.3（D18–D20）；新增 27 项测试 / 全量 281 项通过 / 端到端脚本跑通后删除；未执行 git 提交 |
| 2026-12-15 | v1.7 | 阶段八收尾核验：全局版本栏补“派生自 xxx + 只读范围”提示（`VersionBar.vue`）；真实库只读复验对比接口（A001/A002 变化、A003 与计划 CH01 第三批无差异、非同源 409、同版本 200）；`manage.py showmigrations` 确认 0002 已应用；全量 281 项测试、`check` 0 issues、`npm run build` 复跑通过；记录文件与实现状态一致；仍未执行 git 提交 |
| 2026-12-15 | v1.8 | V196–V197：对比页取消手填主键，改为考生按编号/姓名、计划按“高中+批次+类别”下拉选择（切换类型自动清空旧结果，结果头显示所选对象）；D17 标记已修复；契约升 v1.4（接口字段与错误码不变）；`npm run build` 通过；README、启动说明、案例说明、答辩卡片同步“下拉选择”口径；仍未执行 git 提交 |
| 2026-12-15 | v1.9 | V198：志愿与自主招生资格列表补只读展示字段（考生编号/姓名、高中名称），前端用名称列替换外键 ID 列；283 项测试通过、`check` 0 issues、`npm run build` 成功；契约升 v1.5（§2.6/§2.7 字段说明），`plan.md`、README、启动说明同步；仍未执行 git 提交 |
| 2026-12-15 | v1.10 | 演示库清理（经负责人确认）：删除 `v-demo-seed`、`v20261215-01`、`v20261215-02` 三个 locked 版本及其 3 条运行与结果数据（按 `Run` → `Choice/Qualification/Student/Plan/HighSchool/JuniorSchool/RuleConfig/DataGeneration/ImportJob` 顺序清理，规避 `PROTECT`）；保留 `vcase-before` / `vcase-after`，两条运行均为 succeeded、各 9 条录取 / 14 条志愿结果 / 6 条计划余额；README、启动说明、本文件同步说明；未改代码、未执行 git 提交 |
| 2026-12-15 | v1.11 | V199：修复基础数据列表/写入不跟随所选版本（D21）——列表带 `data_version_id` 并在版本切换时重载，六类写入统一带所选版本；`npm run build` 成功；契约升 v1.6（§2.0 版本参数必传），`project.md` 升 v1.9；未改后端代码、未执行 git 提交 |
| 2026-12-21 | v1.12 | V200：补修 D21 残留——基础数据“重置”回填顶栏所选版本（六类共用）、远程搜考生带 `data_version_id`、总览考生/计划统计跟随所选版本、运行域（运行详情/考生结果/计划结果/初中名额）下拉按 `run.data_version_id` 取选项；`npm run build` 成功；`manage.py check` 0 issues、`manage.py test` 283 项通过；浏览器与接口级实测通过（临时账号测后已删）；契约升 v1.7（§2.0 补重置与运行域口径），`project.md` 升 v1.10（新增 D22）、`plan.md` 新增 V200；未改后端代码、未执行 git 提交 |
| 2026-12-21 | v1.13 | 文档口径中性化：明确“数据不入库”（仓库只含代码/迁移/生成命令；版本清单与主键 id 因环境而异；可复现数据集只有 `seed_demo_data` 与 `seed_case_data`）；§1 数据库行、§4.1、§4.2、§6 第 3 条改为中性表述；V200 行去掉本机 id/版本号；移除对已删除的案例演示说明文件的引用，统一指向 `滑档案例答辩卡片.txt` |
| 2026-12-21 | v1.14 | 历史验收证据行去本机化：V195「版本 32」→「非同源（无关）版本」、V199 的行主键/计划编号 → 文字描述、阶段六浏览器验收行的运行编号 → 「切换运行 / 基准运行 ↔ 对比运行」 |
| 2026-12-21 | v1.15 | V201：招生计划年份口径收敛——招生计划页去掉年份筛选与年份输入（保存自动带入版本年份）；`PlanSerializer` 与 CSV 导入校验计划 `year` 必须等于 `DataVersion.year`（400 / `YEAR_MISMATCH`）；新增 3 项测试；契约升 v1.8（§2.5）、`project.md` 升 v1.12 |
| 2026-12-21 | v1.16 | V202：界面去主键化——基础数据六类列表与结果页不再展示 `id`/计划 ID；志愿页「计划」列改为业务键并可点击跳招生计划页按业务键筛出唯一一行；后端补 `Choice` 只读展示字段、计划业务键同版本查重、计划下拉 `label`、统计补 `junior_school_name`；契约升 v1.9（§2.0/§2.5/§2.7/§3.2/§4.5）、`project.md` 升 v1.13 |
| 2026-12-21 | v1.17 | 合并远端 main（五角色权限/审批/冻结/脱敏等，61 文件 + 4 个迁移）并解冲突（`README.md`、`backend/catalog/views.py`、`frontend/src/views/DashboardView.vue`、`项目启动说明.txt` 采用“双方保留”；StatsView 冲突上一轮已解）；随后 `migrate` 应用 `catalog.0003/0004`、`runs.0002`、`simulation.0002`（`makemigrations --check` 无遗漏）、`setup_roles` 同步五角色并统一重置五账号密码；清理遗留超级用户与旧 `operator` 组；`manage.py check` 0 issues、`manage.py test` 322 项 OK、`npm run build` 通过；浏览器复验前端显示（重置保留版本、无 `ID` 列、志愿「计划」列）与统计图 4 种类型切换仍在 |
| 2026-12-21 | v1.18 | 最终交付文档收口：契约升 v2.0 回填阶段九/十（五角色权限矩阵、`permissions`、数据冻结/解冻、规则审批、成绩审计、运行删除、viewer 脱敏、对账硬门禁与新错误码）；`plan.md` 补阶段九/十（V203–V208 / V209–V214）、交付物“三个账号”改五角色、通用要求权限改五角色矩阵；`progress.md` 补 §3.9/3.10 验收记录、§6 回归数改 322；README / 启动说明 / 五角色说明删除已删分支引用；删除 `frontend/README.md`（Vite 模板，无项目信息）；`project.md` 补五角色权限体系说明 |
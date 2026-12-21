# 广州中考公办高中录取模拟系统 — 交付清单

Django 5.2 + DRF 后端、Vue 3 + Vite 前端、MySQL 8。功能覆盖：数据版本与六类基础数据、CSV 导入、四批数据生成、规则参数与梯度预览、运行生命周期（预检/执行/轮询/取消）、四批投档算法、结果查询、统计、CSV 导出、两次运行对比（含同源派生版本的跨版本对比）。

## 1. 交付内容

| 类别 | 位置 | 说明 |
|---|---|---|
| 后端代码 | `backend/` | `catalog` / `imports` / `simulation` / `runs` / `results` 五个 app，迁移齐全 |
| 前端代码 | `frontend/` | 14 条路由，`npm run build` 通过；`dist/` 与 `node_modules/` 不入库 |
| 接口契约 | `接口契约草案.md` | v1.9，唯一权威规格；文末 §7.7 为实现偏差附录 |
| 计划 | `plan.md` | 阶段一~八计划与 V1–V202 验收编号，全部完成 |
| 规则与偏差 | `project.md` | 红线、环境事实、已知偏差 D1–D22 及处置结论 |
| 进度 | `progress.md` | 当前状态、各阶段证据、维护事项 |
| 启动说明 | `项目启动说明.txt` | 安装、环境变量、启动、账号、接口速览、常见问题 |
| 演示数据 | `manage.py seed_demo_data` | 固定 seed，幂等重建 `v-demo-seed` |
| 滑档案例数据 | `manage.py seed_case_data` | 生成同源版本对 `vcase-before` / `vcase-after`（2 初中 / 4 高中 / 12 考生 / 6 计划 / 14 志愿） |
| 案例答辩卡片 | `滑档案例答辩卡片.txt` | 用案例数据现场演示任务书要求的滑档与边界场景的逐卡片口径 |
| 测试 | `backend/**/tests*.py` | 283 项，全部通过 |

## 2. 快速启动

1）设置环境变量（PowerShell，只对当前窗口有效）：

```powershell
$env:DB_PASSWORD = "<本机 MySQL root 密码>"
$env:DJANGO_SECRET_KEY = "<随机长字符串；开发可省略，默认值为仅开发占位>"
```

2）后端：

```powershell
cd backend
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py seed_demo_data   # 可选：重建通用演示数据
.venv\Scripts\python.exe manage.py seed_case_data    # 可选：生成滑档案例数据（已存在会报错，加 --reset 重建）
.venv\Scripts\python.exe manage.py runserver
```

3）前端（另开终端）：

```powershell
cd frontend
npm install
npm run dev
```

4）浏览器访问 `http://localhost:5173/`；健康检查 `http://127.0.0.1:8000/api/health/` 的 `database` 应为 `ok`。

## 3. 演示账号

| 用户名 | 角色 | 说明 |
|---|---|---|
| `admin` | operator（同时为超级用户） | Django Admin 与写操作 |
| `operator` | operator | 业务写 + 运行 |
| `viewer` | viewer | 只读（写操作 403） |

账号与密码不在仓库中：每个环境自行创建上述三个账号（`manage.py createsuperuser` 创建后，把用户加入 `operator` / `viewer` 组，详见 `项目启动说明.txt` 第六章）；密码不写入仓库与文档，修改用 `manage.py changepassword <用户名>`。

## 4. 演示数据与演示路径

> **数据不入库（重要）**：本仓库只包含代码、迁移与数据生成命令，**不包含任何业务数据**。数据库 `gz_admission` 由每个环境自行初始化（`migrate` + 生成命令 + 导入），因此**各环境的数据版本清单、数据行数、主键 `id` 均可能不同，本文档不记录某一台机器上的版本现状**；账号同样不入库，见第 3 节。

可复现的数据集（在每个环境执行对应命令即可得到内容一致的数据；主键 `id` 仍因环境而异）：

| 数据集 | 生成命令 | 规模 | 说明 |
|---|---|---|---|
| 通用演示数据 `v-demo-seed` | `manage.py seed_demo_data` | 4 初中 / 6 高中 / 120 考生 / 26 计划 | 固定 `seed=20261201`，幂等，可重复执行 |
| 滑档案例版本对 `vcase-before` / `vcase-after` | `manage.py seed_case_data`（`--reset` 重建） | 2 初中 / 4 高中 / 12 考生 / 6 计划 / 14 志愿 | 命令内写死数据与 `SEED=20261215`；两版本同源，只差 A002 的志愿 |

其它版本由各环境在「数据生成」或「数据导入」中自行产生：生成记录保存 `seed / scale / options`，用相同参数可复现同一份内容（主键 `id` 仍因环境而异）。文档中出现的 `id`、版本号仅作某次验收的证据示例，不应作为操作依据。

`manage.py seed_demo_data` 默认生成版本 `v-demo-seed`（draft，seed=20261201）：

- 4 所初中、6 所高中、120 名考生、26 条计划、64 条资格、1131 条志愿
- 规则：控制线 492、G₁ 680.8、梯度 40，梯度线 `[680.8, 640.8, 600.8, 560.8, 520.8, 492]`
- 可重复执行：同一版本号会复用并重建数据，结果一致；锁定版本拒绝重建

演示路径：数据版本 → 数据生成 → 规则参数 → 运行预检 → 分批执行 → 结果（考生 / 计划 / 初中名额 / 统计）→ CSV 导出 → 两次运行对比。

### 4.2 滑档案例数据（任务书四·2·必做(5)）

`manage.py seed_case_data` 生成一对**同源版本**，用于演示“只调整高分考生志愿、其余不变、重新投档后对比”：

| 版本号 | 状态 | 说明 |
|---|---|---|
| `vcase-before` | locked | 调整前：12 名考生、6 条计划、14 条志愿；A002（乙，698 分）第三批滑档 |
| `vcase-after` | locked | 调整后：`vcase-before` 的派生版本，只把 A002 的志愿改成第三批第一志愿；A002 录取、A001 滑档 |

- 规则：全市最低控制线 600、第一梯度线 720（手动）、梯度间隔 40，梯度线 `[720, 680, 640, 600]`。
- 派生版本只允许改**志愿**与**规则参数**；高中、初中、考生、招生计划、自主招生资格一律只读（`409 DERIVED_VERSION_READ_ONLY`）。
- 对比页只列出与基准运行**同源**（血缘根相同）的运行；非同源返回 `409 RUN_NOT_COMPARABLE`。
- 对比对象不需要记主键：考生按编号/姓名（如 `A001 · 甲（690 分）`）、计划按“高中+批次+类别”下拉选择，接口仍以主键传参。
- 版本清单随各环境数据库而定：执行 `seed_case_data` 即生成上表这对同源版本；需要通用演示数据时另执行 `seed_demo_data` 生成 `v-demo-seed`，两者互不影响，可同时存在。
- 逐步演示路径与每个特例的讲解口径见 `滑档案例答辩卡片.txt`。

## 5. 验收摘要

### 5.1 阶段七（V176–V185）

| 验收项 | 结果 |
|---|---|
| V176 启动说明与文档索引 | 已补账号、环境变量、接口速览与四份 md 索引 |
| V177 契约升 v1.2 | 回填 D1/D2/D4，新增 §7.7 偏差附录，版本记录留痕 |
| V178 全量回归 | `manage.py check` 0 issues；254 项测试 0 failure / 0 error |
| V179 前端构建 | `npm run build` 成功；`dist/` 未入库 |
| V180 端到端演示 | 真实 HTTP 全链路（建版本→生成→规则→预检→执行→结果→统计→CSV→第二次运行→对比）全部通过；临时版本与临时账号已清理 |
| V181 安全检索 | 仓库无密码 / `SECRET_KEY` / token 明文，日志无敏感信息 |
| V182 数据库密码 | `settings.py` 仅读环境变量 `DB_PASSWORD`，默认空串 |
| V183 迁移可重建 | 空库 `migrate` 全部 app 成功；`seed_demo_data` 幂等重建演示数据 |
| V184 文档一致性 | 三份 md、契约与实现状态一致 |
| V185 交付清单 | 本文件 |

### 5.2 阶段八（V186–V202，同源派生版本跨版本对比 + 滑档案例）

| 验收项 | 结果 |
|---|---|
| V186 迁移 | `DataVersion` 增 `lineage_root` / `source_version`，迁移 `catalog.0002` 在真实库执行成功 |
| V187–V188 复制 | 复制记录血缘（可二次复制仍同一血缘根）并复制 `RuleConfig`，派生版本可直接运行 |
| V189–V190 写白名单 | 派生版本五类基础数据 409 `DERIVED_VERSION_READ_ONLY`；志愿与规则参数可写；全局版本栏显示“派生自 xxx”与只读范围提示 |
| V191 对比准入 | 同源跨版本 200；非同源 409 `RUN_NOT_COMPARABLE`；同版本对比不变 |
| V192 业务键对齐 | 考生按 `student_no`、计划按业务键、志愿按 `(batch, order_no)` 对齐；计划业务键重复给 `warnings` |
| V193 案例数据 | `seed_case_data` 生成 12 考生 / 6 计划 / 14 志愿与 `vcase-before`、`vcase-after`；重复执行报错、`--reset` 可重建 |
| V194 回归 | `manage.py check` 0 issues；281 项测试全部通过；`npm run build` 成功 |
| V195 演示可复现 | 端到端脚本（登录→生成案例→双版本运行→对比→断言）通过；真实库只读复验：A001 `admitted→not_admitted`、A002 `not_admitted→admitted`、A003 与计划 CH01 第三批无差异；与案例说明的人工推演一致；脚本用后删除 |
| V196 对比页选对象 | 取消手填主键：考生按编号/姓名、计划按“高中+批次+类别”下拉选择（可按批次过滤）；切换类型自动清空旧选择与旧结果；结果头显示所选对象 |
| V197 收尾回归 | `npm run build` 通过；契约升 v1.4（仅补前端选择方式与 D17 状态）；README/启动说明/案例说明/答辩卡片口径同步 |
| V198 列表可读性 | 志愿与自主招生资格列表返回只读 `student_no` / `student_name` / `high_school_name`，页面用“考生编号 + 姓名 + 高中”替换外键 ID 列；283 项测试、`check` 0 issues、`npm run build` 通过；契约升 v1.5 |
| V199 版本过滤修复 | 基础数据列表补 `data_version_id` 并随版本切换重载，六类写入统一带所选版本；修复“顶栏选 `vcase-before`、表格显示 `vcase-after`”的串数据（`project.md` D21）；`npm run build` 通过；契约升 v1.6 |
| V200 版本参数补齐 | 基础数据“重置”回填顶栏所选版本（六类共用）；远程搜考生带 `data_version_id`；总览考生/计划统计跟随所选版本；运行详情/考生结果/计划结果/初中名额下拉按 `run.data_version_id` 取选项（`project.md` D22）；`npm run build` 通过；契约升 v1.7 |
| V201 招生计划年份收敛 | 招生计划页去掉「年份」筛选与「招生年份」输入框，保存时自动带入数据版本年份；后端校验计划 `year` 必须等于所属版本 `year`（不一致 400，CSV 导入为 `YEAR_MISMATCH`）；契约升 v1.8 |
| V202 界面去主键化 | 高中/初中/招生计划/自主招生资格/志愿列表去掉 `ID` 列；志愿页「计划」列改为业务键（第N批 · 高中 · 类别 · [初中]），点击跳招生计划页并自动筛出唯一一行；结果页与统计图不再显示计划 ID；后端补志愿只读展示字段、计划业务键同版本唯一校验、计划下拉 `label`；契约升 v1.9 |

## 6. 已知约束

- 投档执行为进程内线程，**必须单进程 `runserver`**；多 worker 部署会与轮询/取消失配。
- 派生版本只允许改志愿与规则参数；改基础数据请新建/重新生成版本（否则 409 `DERIVED_VERSION_READ_ONLY`）。
- 跨版本对比仅限同源版本；非同源一律 409 `RUN_NOT_COMPARABLE`。
- 招生计划 `year` 恒等于所属数据版本 `year`（前端不再提供年份筛选/输入；写入不一致 400，CSV 导入为 `YEAR_MISMATCH`）。
- 基础数据与结果页不展示全局自增 `id`（接口仍返回），统一用业务编号/业务键定位；计划业务键（高中 + 批次 + 类别 + 第二批初中）同版本内唯一。
- 导入仅支持 CSV；`.xlsx` 返回 400 `UNSUPPORTED_FORMAT`。
- 幂等记录存 LocMem，进程重启后失效。
- 认证请求头为 `Token <key>`（不是 `Bearer`）；分页 `page_size` 默认 20、上限 200，响应仅 `{count, results}`。
- 完整偏差登记见 `接口契约草案.md` §7.7 与 `project.md` §6。

## 7. 测试与检查

```powershell
cd backend
$env:DB_PASSWORD = "<本机 MySQL root 密码>"
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test
```
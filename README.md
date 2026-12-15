# 广州中考公办高中录取模拟系统 — 交付清单

Django 5.2 + DRF 后端、Vue 3 + Vite 前端、MySQL 8。功能覆盖：数据版本与六类基础数据、CSV 导入、四批数据生成、规则参数与梯度预览、运行生命周期（预检/执行/轮询/取消）、四批投档算法、结果查询、统计、CSV 导出、两次运行对比（含同源派生版本的跨版本对比）。

## 1. 交付内容

| 类别 | 位置 | 说明 |
|---|---|---|
| 后端代码 | `backend/` | `catalog` / `imports` / `simulation` / `runs` / `results` 五个 app，迁移齐全 |
| 前端代码 | `frontend/` | 14 条路由，`npm run build` 通过；`dist/` 与 `node_modules/` 不入库 |
| 接口契约 | `接口契约草案.md` | v1.6，唯一权威规格；文末 §7.7 为实现偏差附录 |
| 计划 | `plan.md` | 阶段一~八计划与 V1–V199 验收编号，全部完成 |
| 规则与偏差 | `project.md` | 红线、环境事实、已知偏差 D1–D20 及处置结论 |
| 进度 | `progress.md` | 当前状态、各阶段证据、维护事项 |
| 启动说明 | `项目启动说明.txt` | 安装、环境变量、启动、账号、接口速览、常见问题 |
| 演示数据 | `manage.py seed_demo_data` | 固定 seed，幂等重建 `v-demo-seed` |
| 滑档案例数据 | `manage.py seed_case_data` | 生成同源版本对 `vcase-before` / `vcase-after`（2 初中 / 4 高中 / 12 考生 / 6 计划 / 14 志愿） |
| 案例操作说明 | `滑档案例演示说明.txt` | 用案例数据现场演示任务书要求的滑档与边界场景 |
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

密码不写入仓库与文档，向创建者索取；修改用 `manage.py changepassword <用户名>`。

## 4. 演示数据与演示路径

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
- 当前演示库只保留这两个版本（`v-demo-seed` 与两个临时版本已清理）；需要通用演示数据时重新执行 `seed_demo_data` 生成 `v-demo-seed`，不影响案例版本。
- 逐步演示路径与每个特例的讲解口径见 `滑档案例演示说明.txt`。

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

### 5.2 阶段八（V186–V199，同源派生版本跨版本对比 + 滑档案例）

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

## 6. 已知约束

- 投档执行为进程内线程，**必须单进程 `runserver`**；多 worker 部署会与轮询/取消失配。
- 派生版本只允许改志愿与规则参数；改基础数据请新建/重新生成版本（否则 409 `DERIVED_VERSION_READ_ONLY`）。
- 跨版本对比仅限同源版本；非同源一律 409 `RUN_NOT_COMPARABLE`。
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
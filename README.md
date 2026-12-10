# 广州中考公办高中录取模拟系统 — 交付清单

Django 5.2 + DRF 后端、Vue 3 + Vite 前端、MySQL 8。功能覆盖：数据版本与六类基础数据、CSV 导入、四批数据生成、规则参数与梯度预览、运行生命周期（预检/执行/轮询/取消）、四批投档算法、结果查询、统计、CSV 导出、两次运行对比。

## 1. 交付内容

| 类别 | 位置 | 说明 |
|---|---|---|
| 后端代码 | `backend/` | `catalog` / `imports` / `simulation` / `runs` / `results` 五个 app，迁移齐全 |
| 前端代码 | `frontend/` | 14 条路由，`npm run build` 通过；`dist/` 与 `node_modules/` 不入库 |
| 接口契约 | `接口契约草案.md` | v1.2，唯一权威规格；文末 §7.7 为实现偏差附录 |
| 计划 | `plan.md` | 阶段一~七计划与 V1–V185 验收编号，全部完成 |
| 规则与偏差 | `project.md` | 红线、环境事实、已知偏差 D1–D17 及处置结论 |
| 进度 | `progress.md` | 当前状态、各阶段证据、维护事项 |
| 启动说明 | `项目启动说明.txt` | 安装、环境变量、启动、账号、接口速览、常见问题 |
| 演示数据 | `manage.py seed_demo_data` | 固定 seed，幂等重建 `v-demo-seed` |
| 测试 | `backend/**/tests*.py` | 254 项，全部通过 |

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
.venv\Scripts\python.exe manage.py seed_demo_data   # 可选：重建演示数据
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

## 5. 验收摘要（阶段七 V176–V185）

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

## 6. 已知约束

- 投档执行为进程内线程，**必须单进程 `runserver`**；多 worker 部署会与轮询/取消失配。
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
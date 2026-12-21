# plan.md — 广州中考公办高中录取模拟系统 · 开发计划书

> 版本：v1.10 ｜ 更新日期：2026-12-15
> 定位：从项目起点到最终交付的**全阶段计划与验收清单**。
> 配套：`project.md`（红线与边界，优先于本文件）、`progress.md`（当前进度）、`接口契约草案.md`（接口唯一权威，v1.3）。
>
> **版本规则**
> 1. 本文件有版本号，计划调整时升版，并在文末「版本记录」写明改了什么。
> 2. 阶段一旦开工，该阶段的验收编号不得重排；新增项追加到该阶段末尾。
> 3. 阶段性收尾时可整体重排后续未开工阶段，但必须记录变更原因。
> 4. 本文件只引用契约章节号，**不复制**契约中的字段表、枚举表与算法细则。

---

## 0. 项目交付物总览

| 类别 | 交付物 |
|---|---|
| 代码 | `backend/`（Django + DRF）、`frontend/`（Vue 3 + Vite） |
| 数据库 | MySQL `gz_admission`，全部迁移可从零重建 |
| 文档 | `README.md`、`project.md`、`plan.md`、`progress.md`、`接口契约草案.md`（v2.0）、`项目启动说明.txt`、`滑档案例答辩卡片.txt` |
| 演示 | 五角色账号（admin / data_admin / rule_manager / run_manager / viewer，仅用户名与角色，由 `manage.py setup_roles` 创建/同步）、一份可复现的演示数据版本 `v-demo-seed`（运行记录由演示流程现场生成）、一套同源滑档案例数据 `vcase-before` / `vcase-after`（由 `seed_case_data` 生成） |
| 验收 | 阶段一~八验收清单全部通过，证据为真实命令输出或浏览器可见状态 |

---

## 1. 里程碑总览

| 阶段 | 主题 | 验收编号 | 状态 |
|---|---|---|---|
| 一 | 认证、权限、统一错误体、健康检查 | V1–V28 | 已完成 |
| 二 | 元数据/选项、数据版本、六类基础数据 CRUD、bulk | V29–V63 | 已完成 |
| 三 | 数据导入（CSV、模板、dry_run、部分成功） | V64–V84 | 已完成 |
| 四 | 数据生成、规则参数、梯度预览 | V85–V108 | 已完成 |
| 五 | 运行生命周期（预检/执行/轮询/取消）、余额、流水、事件、对账、投档算法 | V109–V145 | 已完成 |
| 六 | 结果查询、统计、CSV 导出、两次运行对比 | V146–V175 | 已完成（2026-12-10） |
| 七 | 收尾：契约升版、部署与 DEBUG、全量回归、交付 | V176–V185 | 已完成（2026-12-10） |
| 八 | 同源派生版本跨版本对比 + 滑档案例数据（任务书四·2·必做(5)） | V186–V202 | 已完成（2026-12-15） |
| 九 | 五角色权限与审批流程（冻结/解冻、规则审批、成绩审计、版本治理） | V203–V208 | 已完成（2026-12-21） |
| 十 | 界面最小权限、运行清理、viewer 脱敏、admin 后台只读约束 | V209–V214 | 已完成（2026-12-21） |

跨阶段通用要求见第 10 节。

---

## 2. 阶段一：认证与权限（已完成，V1–V28）

> 注：本节“operator / viewer 两种角色”为阶段一当时口径；角色体系已于阶段九升级为五角色（见 §9.1），最终权限以契约 §6 为准。

**目标**：前后端可登录，接口区分 operator/viewer，错误体统一。

**范围**：`backend/accounts/`（登录/登出/me、IsOperator）、`backend/core/`（ApiError、异常处理、TraceIdMiddleware）、`frontend` 登录页与拦截器。

**验收要点（V1–V28 归并）**
- 登录成功返回 `{user:{id,username,role}, token}`；错误密码与不存在用户返回同一 `INVALID_CREDENTIALS`。
- 缺用户名/密码 → 400 且 `field_errors` 含字段；GET 登录接口 → 405。
- 无 token/坏 token 访问 `/api/auth/me/` → 401 `UNAUTHENTICATED`。
- `me` 返回角色；`logout` 后原 token 失效。
- 每个响应带 `trace_id`，且逐请求唯一。
- viewer 访问 operator 专属视图 → 403 `PERMISSION_DENIED`；无组用户同样 403。
- 全局默认 `IsAuthenticated`；仅登录接口与健康检查放行。
- 前端：token 持久化、401 跳登录、403 提示、路由守卫。

**结论**：通过（详见 `progress.md` 阶段一记录）。

---

## 3. 阶段二：基础数据域（已完成，V29–V63）

**目标**：数据版本页与基础数据页从 404 变为真实可用。

**范围**：新增 `backend/catalog/`、`backend/core/pagination.py`、`backend/core/idempotency.py`；修改 `config/settings.py`（INSTALLED_APPS + 分页）与 `config/urls.py`。

**核心决定**
- 方案 A：六类数据都带 `data_version_id`；未传时读写均取最新版本（id 最大）；版本间隔离，clone 复制数据行。
- 分页 `{count, results}`，`page_size` 默认 20、上限 **200**（见 `project.md` D1）。
- 幂等键 10 分钟窗口；锁定版本写入 409；仅 draft 版本可删除。

**验收分组**
- A 元数据与数据版本 V29–V39
- B 六类 CRUD V40–V53
- C 权限与锁定 V54–V58
- D 回归与安全 V59–V63（V59 浏览器六页/CRUD/版本新建与复制提示/viewer 只读；V60 check+47 项测试；V61 构建；V62 敏感信息检索；V63 login→me→logout、迁移、账号基线）

**结论**：V29–V63 全部通过（证据见 `progress.md`）。

---

## 4. 阶段三：数据导入（V64–V84）

**目标**：六类基础数据支持 CSV 导入，先校验后落库，允许部分成功。

**契约依据**：§3.5（`POST /api/imports/`、`GET /api/imports/{id}/`、`GET /api/imports/templates/{entity}/`）、§0.6 幂等、§0.5 错误体。

**本阶段决定（2026-12-03 用户拍板）**
- 仅支持 CSV，**不引入 openpyxl**，不修改依赖清单；`.xlsx/.xls` → 400 `UNSUPPORTED_FORMAT`（契约允许 xlsx/csv，本期收窄，登记 `project.md` D9）。
- 跨实体引用使用业务编号：学校 `code`、考生 `student_no`、计划用 `high_school_code+batch+category+junior_school_code` 复合键。
- 重复数据采用追加：文件内重复保留首行，库内已存在记 `DUPLICATE_IN_VERSION` 并跳过。
- 锁定版本返回 409 `DATA_VERSION_LOCKED`（与阶段二 `CONFLICT` 的差异登记 D8）。
- 导入记录（含 dry_run）持久化到 `ImportJob`。
- dry_run 计数：`imported=0`、`skipped=invalid`、`total=valid+invalid`；`imported+skipped=total` 仅对正式导入成立（D10）。

**允许改动**
- 新增 `backend/imports/`（app：models/serializers/parsers/views/urls/tests/migrations）
- `backend/config/settings.py`：仅 INSTALLED_APPS 增 `imports`
- `backend/config/urls.py`：增 `include('imports.urls')`
- `backend/core/`：仅按需扩展通用工具（不改既有行为）
- `frontend/src/views/ImportView.vue` 与 `frontend/src/api/index.js`：仅联调修复

**禁止改动**
- 六类模型字段与阶段二接口行为、`/api/auth/*`、契约文件、`项目启动说明.txt`、依赖清单

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V64 | 匿名 GET `/api/imports/templates/students/` | 401 `UNAUTHENTICATED` |
| V65 | operator GET students 模板 | 200 文件流，`text/csv; charset=utf-8`，`template_students.csv`，UTF-8 BOM，文件可被 Excel 打开 |
| V66 | 依次下载六类模板 | 六类均 200，文件名分别为 `template_{entity}.csv` |
| V67 | `dry_run=true` 上传全合法 CSV | 200，`status=validated`，`imported=0`，`total=valid` |
| V68 | `dry_run=true` 上传含 2 行非法 | 200，`errors` 逐行含 `row/field/code/message/raw`，`total=valid+invalid` |
| V69 | 正式导入含 2 行非法 | 201，`status=partial_success`，`imported+skipped=total`，合法行落库 |
| V70 | 上传全部非法行 | 422 `IMPORT_NO_VALID_ROWS`，库内无新增 |
| V71 | 不传 `data_version_id` | 400，`field_errors.data_version_id` |
| V72 | 向 locked 版本导入 | 409 `DATA_VERSION_LOCKED` |
| V73 | viewer POST `/api/imports/` | 403 `PERMISSION_DENIED` |
| V74 | 缺 `Idempotency-Key` | 400，`field_errors['Idempotency-Key']` |
| V75 | 同 key 重复提交同一文件 | 第二次回放首次响应，不产生重复数据 |
| V76 | GET `/api/imports/{id}/` | 返回导入状态与统计（含 `errors`） |
| V77 | GET 不存在的 import id | 404 `NOT_FOUND` |
| V78 | `entity` 传非法值 | 400，`field_errors.entity` |
| V79 | 上传 `.xlsx` 文件 | 400 `UNSUPPORTED_FORMAT`（本期只收 CSV） |
| V80 | 导入 choices：行内计划业务键解析不到，或批次规则不符 | 该行进 `errors` 并被跳过，不落库 |
| V81 | 导入后查基础数据列表 | 条数与导入 `imported` 一致 |
| V82 | 前端 ImportView 全流程 | 选版本/选类型/上传→dry_run 错误表→确认导入→成功提示与计数 |
| V83 | viewer 打开 ImportView | 写入口禁用；直接调接口 403 |
| V84 | 回归抽样 | 阶段二 `manage.py test catalog` 全通过，V40–V53 抽样不回归 |
| V84-1 | GBK 编码 CSV | 正常解析；无法识别编码 → 422 `IMPORT_BAD_ENCODING` |
| V84-2 | 缺必需列 | 422 `IMPORT_BAD_HEADER`，`field_errors` 指出缺失列 |

**交付物**：导入 app + 迁移、导入测试（不少于 24 项）、前端联调通过、`progress.md` 更新。

---

## 5. 阶段四：数据生成、规则参数、梯度预览（V85–V108）

**目标**：按 seed 可复现地生成模拟数据；维护规则参数；预览完整梯度线。

**契约依据**：§3.6、§3.7、§2.8（`RuleConfig`）、§2.19（梯度与控制线口径）。

**本阶段决定（2026-12-08 用户拍板）**
- 新建单个 `backend/simulation/` app，承载数据生成与规则参数，不拆 `generations/` + `rules/`。
- 生成完整四批数据：第一批自主招生、第二批名额分配、第三批统招、第四批统招；不只生成基础数据。
- 计划数按任务书比例推导：每校总计划 = `quota_per_junior × 初中数 × 2`；第一批自招 = `int(总计划 × 10%)`；第二批每初中名额 = `quota_per_junior`；第三批统招 = 总计划 − 自招 − 名额；第四批校总计划全部计入第四批统招。
- `top10_percent` 算出的 `G₁ < L` 时返回 `422 TIER_LINE_INVALID`，不生成低于控制线的梯度。
- 生成接口 `counts` 返回六类实体实际行数，含 `qualifications`（契约示例未列，作为向后兼容扩展，登记 `project.md` D11）。
- 规则参数未保存时 GET 实时计算返回默认值（`492 / top10_percent / 40`），不落库（D12）；参数非法统一 `422 TIER_LINE_INVALID`，考生数为 0 为 `422 G1_NO_STUDENTS`（D13）。

**本阶段新增结构（`backend/simulation/`）**
- `models.py`：`DataGeneration`（生成任务与 counts）、`RuleConfig`（每版本一条规则快照）。
- `services.py`：`generate_data()`（清空重建、固定 seed、四批数据）、`compute_tiers()`（G₁/tier_lines）、`rule_config_payload()`。
- `views.py` / `urls.py`：`POST/GET /api/data-generations/`、`GET/PUT /api/rule-configs/current/`、`POST /api/rule-configs/preview-tiers/`。

**生成细则（固定顺序，保证同 seed 可复现）**
- 初中 `J001…`、高中 `H001…`、考生 `考生001…`、高中名 `第X中学`；先建校、再建考生、再建计划、再建资格、最后建志愿。
- 分数 `random.gauss(600, 60)` 截断到 300–750 且保留 1 位小数；同分内 `tie_break_no` 从 1 递增且唯一。
- 每所三批校随机抽取 `min(考生数, max(2, 自招名额 × 2))` 名考生赋予资格，`exam_rank` 校内唯一。
- 志愿：一批仅限有资格者填 1 个；二批限本初中名额计划最多 3 个；三、四批各最多 6 个；批次与计划类别严格匹配。
- 生成前按 `Choice → Qualification → Student → Plan → HighSchool → JuniorSchool` 顺序清空目标版本数据。

**允许改动**
- 新增 `backend/simulation/`（已定，见上文本阶段决定与新增结构）
- `config/settings.py`（INSTALLED_APPS）、`config/urls.py`
- `frontend`：`GenerationView.vue`、`RuleConfigView.vue` 与 `api/index.js` 仅联调修复

**禁止改动**
- 六类字段定义、阶段二接口行为、运行相关表（阶段五才建）、契约与启动说明

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V85 | 匿名 POST `/api/data-generations/` | 401 |
| V86 | operator 按契约 §3.6 请求体生成 | 201，返回 `id/status/seed/counts`，`counts` 与实际行数一致 |
| V87 | 相同 seed+scale+options 连续生成两次 | 两次数据内容完全一致（编号、分数、计划、志愿可比对） |
| V88 | 仅改 seed | 数据内容不同 |
| V89 | 目标版本先手工造数据再生成 | 生成前清空，旧数据不残留（前端需二次确认） |
| V90 | 向 locked 版本生成 | 409 `DATA_VERSION_LOCKED` |
| V91 | viewer POST 生成 | 403 |
| V92 | 缺 `Idempotency-Key` | 400 |
| V93 | GET `/api/data-generations/{id}/` | 返回状态与 counts；不存在 404 |
| V94 | GET `/api/rule-configs/current/?data_version_id=` | 返回字段与契约 §2.8 一致；未保存时返回默认参数 |
| V95 | PUT 保存规则（`top10_percent`） | 200，回填 `first_tier_line` |
| V96 | `top10_percent` 计算 | `k=ceil(N×10%)`，同分整段进入第一梯度 |
| V97 | `manual` 缺 `first_tier_line` | 422 且错误可定位 |
| V98 | `tier_gap<=0`、`city_control_line<0`、考生数为 0 | 422，码分别为 `G1_NO_STUDENTS` 等契约枚举 |
| V99 | 向 locked 版本 PUT 规则 | 409 |
| V100 | viewer PUT 规则 | 403 |
| V101 | POST `preview-tiers`（`top10_percent`） | 200，`tier_lines` 递减且末位不低于控制线 |
| V102 | POST `preview-tiers`（`manual`） | 使用传入 `first_tier_line`，不与库内配置混用 |
| V103 | 预览前后 GET 规则 | 配置未被修改（预览不落库） |
| V104 | 前端 RuleConfigView | 预览梯度线表格/图与接口一致；保存成功提示 |
| V105 | 前端 GenerationView | 生成成功显示 counts；清空已有数据有二次确认 |
| V106 | viewer 打开两页 | 写入口禁用；接口 403 |
| V107 | 回归抽样 | 阶段二测试与 V67–V81 抽样不回归 |
| V108 | 数据规模 | 300 考生规模生成耗时记录实测值（不设硬阈值，但需可演示） |

**交付物**：生成与规则 app + 迁移、测试不少于 20 项、前端两页联调通过。

---

## 6. 阶段五：运行生命周期与过程数据（V109–V145）

**目标**：完成预检 → 异步执行（202+轮询）→ 进度 → 取消 → 余额/结转/事件 → 对账，并正确实现四批投档规则。

**契约依据**：§3.8、§4.1–§4.3、§2.9–§2.18、§2.19（投档口径）、§0.7、§0.8。

> 与契约 §7.2 的顺序差异：预检依赖 `Run` 实体，故把「预检」从第 5 步并入本阶段，阶段四只做生成/规则/预览。

**允许改动**
- 新增 `backend/runs/`（Run、批次状态、余额、流水、事件、预检/对账报告）
- `backend/catalog/`：仅允许为「运行开始自动锁定版本」补充锁定入口（不改既有 CRUD 语义）
- `config/settings.py`、`config/urls.py`
- `frontend`：`RunsView.vue`、`RunDetailView.vue`、`composables/useRunPolling.js`、`useReconciliationGate.js` 仅联调修复

**禁止改动**：结果与统计接口（阶段六）、契约、启动说明、依赖清单

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V109 | 匿名 POST `/api/runs/` | 401 |
| V110 | operator 创建运行 | 201，`run_no` 形如 `RUN-YYYYMMDD-00X`，`status=draft` |
| V111 | 同版本已有运行中再创建 | 409 `RUN_IN_PROGRESS` |
| V112 | 版本不存在或数据不完整 | 409 `DATA_VERSION_NOT_READY` |
| V113 | viewer 创建运行 | 403 |
| V114 | GET `/api/runs/` | 分页；`status`/`data_version_id` 筛选生效；默认 `-created_at` |
| V115 | GET `/api/runs/{id}/` | 详情字段齐全；不存在 404 |
| V116 | POST `/api/runs/{id}/precheck/` | 200 `PrecheckReport`，问题码取自契约 §1 枚举 |
| V117 | 构造无考生/无计划/志愿悬空 | `passed=false`，问题码与场景对应 |
| V118 | 预检通过后 execute `batch=1` | 202 `queued`，返回 `accepted_at` |
| V119 | 未预检直接 execute | 409 `PRECHECK_REQUIRED` |
| V120 | 未执行第一批直接 `batch=3` | 409 `BATCH_OUT_OF_ORDER` |
| V121 | 执行中再次 execute | 409 `RUN_IN_PROGRESS` |
| V122 | 重复执行已完成批次 | 409 `BATCH_ALREADY_COMPLETED` |
| V123 | `batch="all"` | 按 1→2→3→4 执行，终态 `succeeded` |
| V124 | 轮询 `progress` | 字段随执行变化；终态后停止轮询（前端 800ms–1s） |
| V125 | cancel | 202 `cancelled`；已完成批次结果保留 |
| V126 | 取消后再 execute | 拒绝（`RUN_FINISHED` 或契约约定码） |
| V127 | 运行开始 | 数据版本自动 `locked`（契约 §0.8） |
| V128 | 锁定后改基础数据 | 409 |
| V129 | GET `balances` | `batch` 必填；第二批按高中+初中；第三批含 `transferred_in` |
| V130 | GET `transfers` | from/to/high_school 筛选生效；按 `created_at` 升序 |
| V131 | GET `events` | 分页默认 50、上限 200；筛选参数全部生效 |
| V132 | GET `reconciliation` | 返回 `passed` 与明细；运行结束后调用 |
| V133 | 第一批规则 | 按 `exam_rank` 升序；门槛 ≥ 计划控制线；不参与梯度投档 |
| V134 | 第二批规则 | 校内竞争；不同初中名额不互相挤占；同分按 `tie_break_no` |
| V135 | 第三、四批规则 | 梯度线 + 志愿轮次；第四批计划独立、不接收结转 |
| V136 | 结转 | 第一、二批未用计划按契约 §2.12 口径结转，流水与余额一致 |
| V137 | 可复现性 | 同一数据版本 + 同参数两次运行结果一致 |
| V138 | 前端 RunsView / RunDetail | 创建、按批执行、进度轮询、取消按钮状态正确 |
| V139 | 前端门禁 | 预检失败阻断执行；对账 `passed=false` 阻断结果页 |
| V140 | viewer 视角 | 执行/取消入口禁用；接口 403 |
| V141 | 规模实测 | 300 考生 `batch=all` 可完成，记录耗时与峰值数据量 |
| V142 | 数据一致性 | 运行结束对账 `passed=true`；版本计数与结果一致 |
| V143 | 错误体 | 运行相关所有错误均走统一错误体，无裸 500 |
| V144 | 并发保护 | 两个执行请求先后到达只有一个被接受 |
| V145 | 回归抽样 | 阶段二/三/四测试与抽样验收不回归 |

**交付物**：运行 app + 迁移、投档算法实现、测试不少于 35 项、前端两页联调通过。

> 完成情况（2026-12-08）：V109–V145 通过（runs 测试 72 项、全量 205 项、真实 HTTP 44/44、V141 300 考生约 2.3s、浏览器 V138/V140 通过）。V139 的预检阻断已覆盖；对账 `passed=false` 阻断结果页已在阶段六复验通过（见 §7 完成情况）。

---

## 7. 阶段六：结果、统计、导出、对比（V146–V175）

**目标**：结果可查、可统计、可导出 CSV、可对比两次运行。

**契约依据**：§4.4–§4.7、§2.13–§2.15、§1.7 未录取原因码。

**允许改动**
- 新增 `backend/results/`（或复用 `runs/` 内的 results 模块，开工前定并升版）
- `frontend`：结果/统计/对比页与 `api/index.js` 仅联调修复
- `config/settings.py`、`config/urls.py`

**禁止改动**：投档算法（阶段五已定）、契约、启动说明、依赖清单

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V146 | 匿名访问结果接口 | 401 |
| V147 | viewer 访问结果接口 | 200（只读放行） |
| V148 | students 列表筛选 | `status/batch/high_school_id/junior_school_id/keyword/min_score/max_score` 均生效 |
| V149 | 未录取考生 | `admitted_*` 全为 `null` |
| V150 | 考生详情 | 含全部批次志愿与 `reason_code`（契约 §1.7 枚举或 `UNKNOWN`） |
| V151 | plans 列表筛选 | `batch/high_school_id/category/has_remaining` 生效 |
| V152 | 计划详情 | `admitted_students` 分页；无录取时 `min_admitted_score` 与 `last_admitted_student` 均为 `null` |
| V153 | 初中名额详情 | 返回 `junior_school` 与 `plans[]`（`plan_id/high_school_name/initial_quota/admitted_count/remaining_quota`） |
| V154 | stats 概览 | `overview` 字段齐全；`completion_rate` 为 0–1 小数 |
| V155 | stats 分批 | 四批齐全；`admitted_count` 合计与 `overview` 一致 |
| V156 | 分数分布 | 分段计数合计等于总考生数 |
| V157 | `min_score_by_plan` | 与计划结果接口一致 |
| V158 | 前端考生结果页 | 列表/详情/筛选与接口一致 |
| V159 | 前端计划结果页 | 列表/详情/录取名单正确 |
| V160 | 前端初中名额页 | 名额与余额展示正确 |
| V161 | 前端统计页 | ECharts 图与后端数字一致 |
| V162 | 导出 students CSV | `text/csv; charset=utf-8`，UTF-8 BOM，文件名正确 |
| V163 | 导出 plans/transfers/stats | 三类均成功，列头与契约一致 |
| V164 | 导出带筛选 | 导出行数等于同条件列表 `count` |
| V165 | `format=xlsx` | 400 `UNSUPPORTED_FORMAT` |
| V166 | viewer 导出 CSV | 200（只读允许） |
| V167 | diff 考生 | `base/other/changed/choice_diff` 结构正确 |
| V168 | diff 计划 | 三项指标对比正确，`changed` 正确 |
| V169 | diff 跨数据版本 | 按契约拒绝并给出明确错误码 |
| V170 | diff 参数缺失/同时传 | 400，`field_errors` 定位 |
| V171 | 前端对比页 | 差异展示与接口一致 |
| V172 | 前端跨运行隔离 | 切换 `run_id` 重新拉取，不复用旧缓存 |
| V173 | 导出失败 | 返回 JSON 错误，不返回空文件 |
| V174 | 统计与明细一致 | 总数、分批、计划结果三者互相对齐 |
| V175 | 回归抽样 | 阶段二~五测试与抽样验收不回归 |

**交付物**：结果/统计/导出/对比实现、测试不少于 30 项、前端四页联调通过。

> 完成情况（2026-12-10）：V146–V175 通过。落地方式为新增只读 `backend/results/` app（无模型、无迁移）；results 测试 45 项、全量 250 项、真实 HTTP 46/46、浏览器 V158–V161/V171/V172 与对比页通过；V139 对账门禁复验通过（篡改余额 → 阻断且不请求结果接口，恢复后放行）。登记 D16（结果域 ordering 白名单）、D17（对比页按主键输入）。

---

## 8. 阶段七：收尾与交付（V176–V185）

**目标**：把项目整理成可交付、可复现、可演示的最终状态。

**允许改动**：`config/settings.py`（DEBUG/环境变量，需负责人授权）、`接口契约草案.md`（升 v1.2）、`项目启动说明.txt`（由负责人维护，AI 仅提供草案）、三份 md、README 类说明；不得改变已验收接口行为。

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V176 | 启动说明补充演示账号 | 仅用户名+角色，无密码；三份 md 被索引 |
| V177 | 契约升 v1.2 | 回填 D1（page_size 200 / 无 next/previous）、D2（手动锁定）、D4（draft 删除），版本记录留痕 |
| V178 | 全量回归 | `manage.py check` 0 issues；全部测试 0 failure / 0 error |
| V179 | 前端构建 | `npm run build` 成功；`dist/` 不入库 |
| V180 | 端到端演示 | 建版本→导入/生成→规则→预检→执行→结果→统计→导出→对比 全流程走通 |
| V181 | 安全检索 | 仓库无密码/`SECRET_KEY`/token；日志无敏感信息 |
| V182 | 数据库密码 | 改为只读环境变量，默认值不含真实密码（需负责人授权后执行） |
| V183 | 迁移可重建 | 空库 `migrate` 成功；演示数据可由脚本重建 |
| V184 | 文档一致性 | 三份 md 与实现状态一致，无过期描述 |
| V185 | 交付清单 | 代码、文档、演示数据、启动说明齐备；`git` 提交需负责人明确授权 |

> 完成情况（2026-12-10）：V176–V185 通过。契约升 v1.2（回填 D1/D2/D4 + §7.7 偏差附录）；`settings.py` 的 `SECRET_KEY`/`DB_PASSWORD` 改为环境变量；新增 `seed_demo_data` 幂等命令（固定 seed=20261201）；修复 D4 删除 draft 版本的级联顺序；254 项测试通过、`check` 0 issues、`npm run build` 成功、空库 `migrate` 成功、HTTP 全链路演示通过；清理历史测试数据并重建 `v-demo-seed`；新建 `README.md` 交付清单，临时脚本与日志已删除；未执行 git 提交。

---

## 9. 阶段八：同源派生版本跨版本对比与滑档案例（V186–V202）

**背景**：任务书四·2·必做功能(5) 要求“只调整高分考生的志愿、其余保持不变、重新完整投档、对比调整前后结果”，而 v1.2 前的实现要求两次运行必须使用**同一**数据版本，改志愿必须复制版本、复制后版本又因主键重建被 diff 拒绝，功能不可达。

**目标**：用“版本血缘 + 派生版本写白名单 + 业务键对齐”打通该功能，并交付一套小规模滑档案例数据用于现场演示。

**契约依据**：§2.1（血缘字段）、§0.8（派生版本只读）、§3.3（clone 记录血缘）、§3.4/§3.5/§3.6（派生版本拒绝写入）、§4.7（同源准入 + 业务键对齐）。

**允许改动**
- `backend/catalog/`（`DataVersion` 血缘字段与迁移、写白名单、clone、序列化器）
- `backend/results/services.py`（准入校验与业务键对齐）
- `backend/imports/`、`backend/simulation/`（派生版本拒绝）
- `backend/catalog/management/commands/seed_case_data.py`（新增）
- `frontend`：对比页、数据版本页、运行详情错误文案
- 契约升 v1.3、`plan.md`/`progress.md`/`project.md`/`README.md`/`项目启动说明.txt`、`滑档案例答辩卡片.txt`

**禁止改动**：投档算法（阶段五已定）、六类基础数据字段与导入模板、已验收的只读接口行为。

**验收清单**

| # | 步骤 | 期望 |
|---|---|---|
| V186 | 迁移 | `lineage_root` / `source_version` 字段与迁移生成，空库 `migrate` 成功 |
| V187 | 复制血缘 | 复制出的版本 `source_version` = 被复制版本、`lineage_root` = 被复制版本血缘根；二次复制仍指向同一血缘根 |
| V188 | 复制规则参数 | 派生版本自带与来源一致的 `RuleConfig`，可直接运行且梯度线与来源一致 |
| V189 | 派生版本只读 | 高中/初中/考生/招生计划/自主招生资格五类写入 409 `DERIVED_VERSION_READ_ONLY`；导入与数据生成同样 409 |
| V190 | 派生版本可写 | 派生版本内 `Choice` 增删改 2xx、`RuleConfig` PUT 200 |
| V191 | 对比准入 | 同源跨版本 200；非同源 409 `RUN_NOT_COMPARABLE`（“两次运行的数据版本无血缘关系，无法对比”）；同版本对比行为不变 |
| V192 | 业务键对齐 | 跨版本考生按 `student_no`、计划按业务键、志愿按 `(batch, order_no)` 对齐；计划业务键重复取 `id` 最小并 `warnings` 提示 |
| V193 | 案例数据 | `seed_case_data` 生成 2 初中 / 4 高中 / 12 考生 / 6 计划 / 14 志愿与一对同源版本；重复执行报错、`--reset` 可重建 |
| V194 | 回归 | 现有全部测试 + 新增测试全绿；`manage.py check` 0 issues；`npm run build` 成功 |
| V195 | 演示可复现 | 用案例数据在页面完成“调整前 vs 调整后”对比，差异与人工推演一致（逐卡片口径见 `滑档案例答辩卡片.txt`） |
| V196 | 对比页选对象 | 对比页不再手填主键：考生按 `student_no`/姓名下拉（显示 `A001 · 甲（690 分）`），计划按“高中+批次+类别”下拉并可按批次过滤；切换对象类型自动清空旧选择与旧结果 |
| V197 | 收尾回归 | `npm run build` 成功；文档（契约 v1.4、README、启动说明、案例说明、答辩卡片）同步“下拉选择”口径；D17 标记已修复 |
| V198 | 列表可读性 | 志愿与自主招生资格列表输出考生编号/姓名、高中名称（只读字段），前端以名称列替换外键 ID 列；测试与构建全绿；契约升 v1.5 |
| V199 | 版本过滤修复 | 基础数据列表请求带 `data_version_id` 并随版本切换重载；六类写入统一带所选版本，未选版本时提示；修复“顶栏 A 版本、表格 B 版本”串数据（D21）；契约升 v1.6 |
| V200 | 版本参数补齐（D21 残留） | 六类基础数据页“重置”后列表仍为顶栏所选版本（不再回退最新版本）；志愿/资格弹窗远程搜考生只返回所选版本考生；总览“考生/招生计划”统计随所选版本变化；运行详情/考生结果/计划结果/初中名额的下拉选项取自 `run.data_version_id`；`npm run build` 成功；契约升 v1.7 |
| V201 | 招生计划年份口径收敛 | 招生计划页不再提供「年份」筛选与「招生年份」输入（保存时自动带入数据版本年份）；后端校验计划 `year` 必须等于所属版本 `year`，不一致返回 400 `VALIDATION_ERROR`（`field_errors.year`），CSV 导入对应行为 `YEAR_MISMATCH`；契约升 v1.8 |
| V202 | 界面去主键化（业务键展示） | 高中/初中/招生计划/自主招生资格/志愿列表去掉 `ID` 列（改用 `code` / `student_no` / 计划业务键）；志愿页「计划」列可点击跳招生计划页并按业务键唯一筛出该行；后端补 `Choice` 只读展示字段、计划业务键同版本查重、计划下拉 `label`、统计补 `junior_school_name`；契约升 v1.9 |

**交付物**：血缘模型与迁移、写白名单、同源对比与业务键对齐、`seed_case_data` 命令、`滑档案例答辩卡片.txt`、契约 v2.0、新增测试三个模块。

> 完成情况（2026-12-15，维护补丁 V200 / V201 / V202 于 2026-12-21）：V186–V202 通过。`DataVersion` 增 `lineage_root`/`source_version`（迁移 `catalog.0002`）；`catalog/views.py` 新增 `ensure_model_writable` 白名单；`_copy_basic_data` 补复制 `RuleConfig`；`results/services.py` 以 `same_lineage` 替代同版本校验并按业务键对齐；`seed_case_data` 生成 `vcase-before`/`vcase-after`（调整前 9 人录取、调整后仅 A002 顶替 A001）；新增 `catalog/tests_derived.py`、`catalog/tests_case.py`、`results/tests_cross_version.py` 共 27 项测试，全量 281 项通过；临时端到端脚本跑通后已删除；未执行 git 提交。收尾补 `VersionBar.vue` 派生版本“派生自 xxx + 只读范围”提示，并用 DRF 客户端对真实库只读复验（A001/A002 变化、A003 与计划 CH01 第三批无差异、非同源 409 `RUN_NOT_COMPARABLE`、同版本对比 200），复跑 `check`/281 项测试/`npm run build` 全部通过。V196–V197 进一步把对比页“手填考生/计划主键”改为按编号/姓名下拉选择（接口仍按主键传参，D17 标记已修复），`npm run build` 复跑通过。V198 给志愿与自主招生资格列表补只读展示字段（`student_no`/`student_name`/`high_school_name`）并在前端用名称列替换外键 ID 列，283 项测试与构建同轮复跑通过。V199 修复基础数据列表与写入不跟随所选版本（`BaseDataView` 未传 `data_version_id`、后端回退最新版本 → 顶栏 `vcase-before` 却显示 `vcase-after` 数据）：列表随版本切换重载、六类写入统一带版本，`npm run build` 通过，契约升 v1.6 并登记 `project.md` D21。

---

## 9.1 阶段九：五角色权限与审批流程（V203–V208，已完成 2026-12-21）

| # | 步骤 | 期望 |
|---|---|---|
| V203 | 权限体系 | 五角色组（admin / data_admin / rule_manager / run_manager / viewer）；`IsOperator` 仅保留为投档写权限的兼容别名 |
| V204 | 数据冻结 | 冻结 → 数据管理员申请解冻 → 超级管理员审批的闭环；冻结期间基础数据/导入/生成返回 409 `DATA_FROZEN`，运行开始自动锁定并冻结版本 |
| V205 | 规则审批 | 规则管理员保存只写待审批值，审批前沿用已生效规则；存在待审批规则时创建运行返回 409 `RULE_PENDING_APPROVAL`；所有提交/审批/驳回/直接保存写入规则日志 |
| V206 | 成绩审计 | 修改总分/同分序号/公办资格与删除考生必须填写原因；页面修改与 CSV 导入均写入“考生修改记录”，记录不可删改 |
| V207 | 版本治理 | 锁定/删除仅超级管理员；数据管理员可新建/复制草稿、冻结、申请解冻；规则管理员只拿到精简版本列表 |
| V208 | 全量回归 | 当时全量 302 项测试全部通过；`manage.py check` 0 issues；`npm run build` 成功；五账号真实 HTTP 冒烟通过 |

## 9.2 阶段十：界面最小权限 + 运行清理 + viewer 脱敏 + admin 约束（V209–V214，已完成 2026-12-21）

| # | 步骤 | 期望 |
|---|---|---|
| V209 | 界面最小权限 | 预检/执行/取消、基础数据新增/编辑/删除、数据导入上传、数据生成表单、规则编辑表单在无权限角色下不渲染；运行列表「新建运行」仅 `run_manager`/`admin`，删除入口仅 `admin` |
| V210 | 运行清理 | 新增 `runs.RunDeletionLog`（迁移 `runs/0002`）与 `DELETE /api/runs/{id}/`（仅 `admin`，仅终态）、`GET /api/runs/deletion-logs/`（仅 `admin`）；RunsView 增加终态运行删除入口与“运行删除记录”表 |
| V211 | viewer 脱敏 | 新增 `core/masking.py`；考生/资格/志愿/修改历史/运行事件/结果列表详情/计划/对比/学生 CSV 导出对 viewer 统一脱敏 |
| V212 | admin 约束 | 结果接口强制对账门禁（`409 RECONCILIATION_NOT_PASSED`）；Django Admin 业务模型只读（`catalog` / `simulation` / `runs` / `imports`），账号与角色组保持可管理；对账门禁与删除操作均留痕 |
| V213 | 文档同步 | `五角色权限与审批流程说明.md` 增补 3.6–3.8、接口速查与验证记录；契约回填五角色并升 v2.0（§6 五角色/权限矩阵、§2.20 新对象与错误码、各接口权限） |
| V214 | 全量回归 | 阶段十当时 316 项测试全部通过（合入 V200–V202 后全量为 322 项）；`manage.py check` 0 issues；`npm run build` 成功；五账号真实 HTTP 冒烟通过 |

---

## 10. 跨阶段通用要求（每个阶段都必须满足）

1. **权限**：匿名 401；角色权限按 v2.0 五角色矩阵（`admin` / `data_admin` / `rule_manager` / `run_manager` / `viewer`，见契约 §6）裁决，越权 403；`viewer` 只读并脱敏。
2. **分页**：`{count, results}`，`page` 默认 1，`page_size` 默认 20、上限 200；非法参数 400。
3. **错误体**：`{code, message, detail, field_errors, trace_id}`；校验错误必须进 `field_errors`。
4. **幂等**：POST/PUT/PATCH 必须带 `Idempotency-Key`；同 key 不同请求体 409。
5. **锁定**：locked 版本任何写操作 409；运行开始自动锁定。
6. **运行隔离**：所有过程与结果数据挂在 `run_id` 下。
7. **测试**：每阶段新增测试不少于 20 项，且阶段收尾跑全量测试。
8. **证据**：每项验收记录「步骤/期望/实际输出/证据来源」。
9. **文档**：每阶段结束更新 `progress.md`；计划变化升 `plan.md` 版本。
10. **回归**：每阶段收尾抽样回归此前已验收接口。

---

## 11. 风险与依赖

| 风险 | 影响 | 应对 |
|---|---|---|
| 四批投档规则理解偏差 | 结果不可信，返工大 | 阶段五开工前用契约 §2.19 写一份算法伪代码，负责人确认后再编码 |
| 导入模板与前端字段不一致 | 联调反复 | 阶段三开工先读 `baseEntities.js` 与契约 §2.2–2.7 对齐列名 |
| 生成数据与规则参数耦合 | 梯度线不可复现 | 阶段四固定 seed + 参数快照，测试断言可复现 |
| 异步执行与轮询的实现方式 | 202 语义无法满足 | 阶段五采用线程/后台任务 + 数据库状态机，明确不引入 Celery |
| 现有 `catalog` 被阶段五改动 | 阶段二回归 | 锁定入口最小化改动，改前跑 `test catalog` |
| 契约与实现偏差累积 | 后期文档失真 | 阶段七升 v1.2 并回填 D1–D17；阶段八升 v1.3 并登记 D18–D20 |
| 数据规模上升 | 轮询/导出变慢 | 验收规模锁定在几百考生；导出用流式生成作为备选 |
| 跨版本按主键对齐失效 | 复制后对比全量误报“无差异/全差异” | 阶段八统一改业务键对齐（考生号 / 计划业务键 / 批次+志愿序号），并对计划业务键重复给出 `warnings` |

---

## 12. 契约覆盖对照（判断 `接口契约草案.md` 能否删除）

| 契约章节 | 本计划/规则文档是否覆盖 | 说明 |
|---|---|---|
| §0.1–0.8 通用约定 | 已覆盖 | v1.2 已回填分页上限与响应结构（D1）；v1.3 增派生版本只读白名单，其余以契约为准 |
| §1 枚举定义（batch/category/reason_code 等） | 未包含 | 枚举取值表只在契约中，删除会丢规格 |
| §2.1–2.7 六类对象字段 | 未包含 | 已在代码实现，但字段表仍在契约中 |
| §2.8 规则参数 | 未包含 | 阶段四实现时才落地 |
| §2.9–2.18 运行/余额/流水/结果/报告 | 未包含 | 阶段五、六实现时才落地 |
| §2.19 投档口径 | 未包含 | 算法细则是验收依据，不能丢 |
| §3.1–3.4 已实现接口 | 引用覆盖 | 路径与行为记录在 `progress.md` 与代码 |
| §3.5–3.8 导入/生成/规则/运行 | 引用覆盖 | 本文件按章节引用，字段细节仍查契约 |
| §4.1–4.7 过程与结果接口 | 引用覆盖 | 同上 |
| §4.8 页面与接口对照 | 部分覆盖 | 阶段表中列出页面归属 |
| §5 技术栈说明 | 部分覆盖 | `project.md` §2 记录版本，用途说明未复制 |
| §6 登录与权限 | 部分覆盖 | 方案 B 已落地，论证过程未复制 |
| §7 落地建议与版本记录 | 部分覆盖 | 红线与顺序已吸收，原文未复制 |

**结论：契约未被三份文档完整包含，必须保留。** 保留方式：作为接口唯一权威规格，三份文档只引用章节号；已于阶段七升到 v1.2、阶段八升到 v1.3。

---

## 13. 版本记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v1.0 | 2026-12-03 | 首版：阶段一~七全量计划、V64–V185 验收编号、契约覆盖对照、风险表 |
| v1.1 | 2026-12-03 | 阶段三改为仅 CSV（不引入 openpyxl）；更新 V65/V66/V79/V80；新增 V84-1/V84-2；登记 D8–D10 |
| v1.2 | 2026-12-08 | 阶段三标记完成；阶段四定为单个 `simulation` app；写入四批生成公式、生成细则、counts 扩展与规则错误码口径；登记 D11–D13 |
| v1.3 | 2026-12-08 | 阶段四、五标记完成；记录阶段五完成证据与 V139 待阶段六复验事项；登记 D14–D15 |
| v1.4 | 2026-12-10 | 阶段六标记完成；记录结果域落地方式（只读 `results` app）、统计/导出/对比口径与完成证据；V139 复验关闭；登记 D16–D17 |
| v1.5 | 2026-12-10 | 阶段七标记完成；记录契约 v1.2、环境变量化、`seed_demo_data`、D4 修复、全量回归与交付清单（`README.md`）；关闭契约偏差累积风险 |
| v1.6 | 2026-12-15 | 新增阶段八（V186–V195，同源派生版本跨版本对比 + 滑档案例数据）；里程碑表、交付物、风险表补血缘与业务键对齐；契约指向 v1.3，登记 D18–D20 |
| v1.7 | 2026-12-15 | 阶段八收尾：补全局版本栏派生提示与真实库只读对比复验结论（V195 完成情况段）；V186–V195 全部保持完成状态，契约仍为 v1.3 |
| v1.8 | 2026-12-15 | 新增 V196–V197：对比页改为按考生编号/姓名、计划（高中+批次+类别）下拉选择，取消手填主键（D17 已修复）；契约升 v1.4（接口字段不变，仅补前端选择方式与 D17 状态）；阶段八编号区间更新为 V186–V197 |
| v1.9 | 2026-12-15 | 新增 V198：志愿与自主招生资格列表补只读展示字段并在前端用名称列替换外键 ID 列；阶段八区间更新为 V186–V198；契约升 v1.5 |
| v1.10 | 2026-12-15 | 新增 V199：修复基础数据列表/写入不跟随所选版本（D21）；阶段八区间更新为 V186–V199；契约升 v1.6 |
| v1.11 | 2026-12-21 | 新增 V200：补修 D21 残留——基础数据“重置”回填所选版本、远程搜考生带版本、总览统计跟随所选版本、运行域下拉按 `run.data_version_id`；阶段八区间更新为 V186–V200；契约升 v1.7，`project.md` 新增 D22（v1.10） |
| v1.12 | 2026-12-21 | 文档口径中性化：交付物文档清单改为实际存在的文件（`README.md`、`滑档案例答辩卡片.txt`），移除对已删除的案例演示说明文件的引用；契约版本引用 v1.3→v1.7 |
| v1.13 | 2026-12-21 | 新增 V201：招生计划年份口径收敛（前端去掉年份筛选/输入、保存带入版本年份；后端序列化器与 CSV 导入校验 `year` = 版本年份）；阶段八区间更新为 V186–V201；契约升 v1.8，`project.md` 升 v1.12 |
| v1.14 | 2026-12-21 | 新增 V202：界面去主键化（列表/结果页不展示 `id`，改业务编号与计划业务键；志愿「计划」列可点击定位招生计划行；后端补只读字段、计划业务键同版本唯一校验、计划下拉 `label`、统计补 `junior_school_name`）；阶段八区间更新为 V186–V202；契约升 v1.9，`project.md` 升 v1.13 |
| v1.15 | 2026-12-21 | 补阶段九/十（V203–V214：五角色权限与审批流程、界面最小权限/运行清理/viewer 脱敏/admin 约束）并同步最终口径：交付物“三个账号”→五角色、跨阶段通用要求权限改五角色矩阵；契约升 v2.0（§6 五角色/权限矩阵/`permissions`、§2.1/§2.8 新字段、§2.20 新对象与错误码、§3.3/§3.4/§3.7/§3.8 新接口、§4 门禁与脱敏） |
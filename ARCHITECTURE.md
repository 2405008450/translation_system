# 项目架构（Architecture）

> 项目名称：**AI Translation System**（项目化翻译工作台 + TM/术语/词汇表资产管理 + 翻译内容校对）
>
> 更新时间：**2026-08-07**
>
> 技术栈：**FastAPI + SQLAlchemy 2 + PostgreSQL(pg_trgm/pgvector) + Redis/ARQ + Vue 3 + Vite + Pinia + vue-i18n + Naive UI + ECharts**
>
> 定位：一个面向内部翻译流程的 Web 工作台，支持项目创建、文件上传、多格式句段抽取、多阶段指派、TM/术语/词汇表辅助、AI 预翻译与修正、参考资料分析、术语与拼写语法 QA、翻译内容校对（基于项目规则 + LLM）、多语种 Excel 校对工作流、批注协作、修订确认、项目合并视图、英美式英语副本、数据看板和译后文件导出。

---

## 1. 顶层目录结构

```text
AI_translation_system12312/
├── app/                         # 后端 Python 包（FastAPI 服务）
│   ├── main.py                  # FastAPI 入口：运行时检查、挂载 API、健康检查、生产 SPA 托管
│   ├── config.py                # pydantic-settings 配置：DB、JWT、Redis、LLM、上传、导入导出队列等
│   ├── database.py              # SQLAlchemy engine / SessionLocal / Base / get_db
│   ├── logging.py               # 后端日志配置
│   ├── models.py                # ORM 模型：项目、文件、句段、TM、术语、词汇表、QA、校对、通知、参考资料等
│   ├── schemas.py               # 认证、匹配候选、导入导出等共享 Pydantic Schema
│   ├── auth.py                  # 密码哈希、JWT、角色/译者类型、权限依赖（含 require_business_manager）
│   ├── routers/
│   │   ├── auth.py              # /api/auth/*：初始化、登录、当前用户、用户管理
│   │   ├── api.py               # 主业务 API：项目、任务、句段、预翻译、TM、QA、翻译内容校对、导出、通知等
│   │   ├── term_base.py         # /api/term-bases*：译后检查术语库
│   │   ├── glossary_base.py     # /api/glossary-bases*：AI 预翻译词汇表
│   │   ├── reference.py         # /api/reference/*：参考资料上传、分析、匹配和应用
│   │   ├── proofreading.py      # /api/.../proofreading*：多语种 Excel 校对工作流
│   │   └── tools.py             # /api/tools/*：独立文档工具（当前为引号转换）
│   ├── services/                # 业务服务层
│   ├── services/adapters/       # 多格式解析与原格式导出适配器
│   ├── services/export_settings/# DOCX 导出样式提取、调整、渲染与接入
│   ├── services/reference_analyzer/ # 参考资料解析、分类、对齐、匹配和 LLM 辅助分析
│   └── services/translation_review/ # 翻译内容校对：规则解析、LLM 批次检查、锚点定位、应用/撤销、Web 验证
│
├── frontend/                    # Vue 3 + Vite 前端
│   ├── package.json             # Vue / Pinia / Router / i18n / Axios / Naive UI / ECharts / Playwright
│   ├── vite.config.ts           # 开发代理：/api -> 后端端口
│   ├── playwright.config.ts     # E2E 测试配置
│   ├── e2e/                     # Playwright 冒烟测试
│   ├── e2e-concurrency/         # 并发 E2E 测试
│   └── src/
│       ├── main.ts              # 前端入口
│       ├── App.vue              # 根组件
│       ├── styles.css           # 全局 UI 样式
│       ├── i18n.ts              # vue-i18n 初始化
│       ├── locales/             # 中文/英文文案
│       ├── api/                 # axios 实例、导入任务、合并视图、校对批次 API 封装
│       ├── router/              # 路由与登录/角色守卫
│       ├── stores/              # Pinia：auth / task / segment / comment / shell / preferences
│       ├── views/               # 项目、任务、工作台、资源库、看板、用户等页面
│       ├── components/          # 工作台、预览、资源导入、批注、QA、校对面板、分页等组件
│       ├── composables/         # toast、confirm、页头、富文本编辑器、工作台快捷键
│       ├── constants/           # 支持格式、语言、状态、LLM 常量
│       ├── utils/               # 预览渲染、下载、SSE、diff、进度、术语匹配等工具
│       └── types/api.ts         # 前后端契约类型
│
├── scripts/                     # 数据库初始化、增量迁移、导入、诊断、部署脚本
│   ├── init_db.sql              # 新库主初始化脚本
│   ├── migrations/              # 容器启动时按顺序幂等执行的 SQL 迁移（0001—0023）
│   ├── run_migrations.sh        # Docker db-migrate 服务入口
│   ├── deploy_prod.sh           # 生产部署辅助脚本
│   ├── import_tm*.py            # TM 导入脚本
│   ├── import_term*.py          # 术语导入脚本
│   └── rebuild_tm_*.py          # TM 归一化字段和向量重建脚本
│
├── tests/                       # pytest 测试与测试素材
├── tools/                       # 批量上传、浏览器下载、XLSX 转 CSV 等运维工具
├── docker/                      # nginx、mihomo、PostgreSQL 初始化等容器配置
├── docs/                        # 开发/测试补充文档（如 e2e-browser-agent 指南）
├── data/                        # 运行期文件存储：file_records / export_tasks / import_tasks / proofreading_exports
├── logs/                        # 后端日志和 pytest 临时目录
├── outputs/                     # 调试导出文件
├── migrations/                  # 历史 SQL 补丁
├── prompt_templates/translation_guidelines/ # 可复用 AI 翻译规则模板
├── Dockerfile                   # 前端构建 + Python 运行时镜像
├── docker-compose.prod.yml      # 生产编排：app、worker、PostgreSQL、PgBouncer、Redis、LanguageTool
├── docker-compose.nginx.yml     # nginx 反向代理编排
├── docker-compose.app-port.yml  # 可选：不启 nginx 时直连发布 app 端口
├── docker-compose.proxy.yml     # mihomo 代理编排
├── docker-compose.db-tunnel.yml # 数据库隧道辅助编排
├── requirements.txt             # 后端依赖
├── pytest.ini                   # pytest 缓存/临时目录配置
├── README.md                    # 使用说明与 API 速查
├── DEPLOYMENT_DOCKER.md         # Docker 部署说明
├── DATABASE_MIGRATION.md        # 数据库迁移说明
├── ARCHITECTURE.md              # 本文件（原 项目基本框架.md）
├── .env.example                 # 开发环境变量模板
└── .env.prod.example            # 生产环境变量模板
```

> 根目录下的 `tm_*.json`、`term_*.json`、下载目录、日志和部分截图是近期资源导出/探测/调试产物，不属于核心代码框架。

---

## 2. 总体架构

```text
┌─────────────────────────────────────────────────────────────────────┐
│ Browser / Vue 3 SPA                                                  │
│ Router + Pinia + vue-i18n + axios + lucide-vue-next                  │
│ 看板 / 项目 / 任务 / 工作台 / TM / 术语库 / 词汇表 / 校对 / 用户 / 指派 │
└─────────────────────────────┬───────────────────────────────────────┘
                              │ HTTP + Bearer JWT / SSE / 文件下载
┌─────────────────────────────▼───────────────────────────────────────┐
│ FastAPI (app/main.py)                                                │
│ ├── /api/auth/*                    app/routers/auth.py               │
│ ├── /api/projects / file-records / translation-memory / ... api.py   │
│ │   含翻译内容校对：translation-review-tasks / -reports / -items     │
│ ├── /api/term-bases*               app/routers/term_base.py          │
│ ├── /api/glossary-bases*           app/routers/glossary_base.py      │
│ ├── /api/reference/*               app/routers/reference.py          │
│ ├── /api/.../proofreading*         app/routers/proofreading.py       │
│ ├── /api/tools/*                   app/routers/tools.py              │
│ ├── /api/health / app-version      健康检查与前端版本                │
│ └── /assets 与 /*                  frontend/dist 生产托管            │
└─────────────────────────────┬───────────────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────────────┐
│ Service 层                                                           │
│ 文件解析/导出、句段保存、匹配、预翻译、英美式转换、修订、批注、指派、│
│ 通知、QA、翻译内容校对（规则+LLM+Web 验证）、多语种 Excel 校对、     │
│ 文档统计、阶段进度、项目同步、参考资料分析、缓存与任务队列          │
└───────────────┬─────────────────────┬───────────────────────────────┘
                │                     │
┌───────────────▼────────────┐ ┌──────▼───────────────────────────────┐
│ PostgreSQL                  │ │ 外部/可选服务                         │
│ pg_trgm + pgvector          │ │ DeepSeek / OpenRouter                  │
│ 项目、文件、句段、TM、术语  │ │ Redis + ARQ（导入/导出/auto-TM/同步/  │
│ 词汇表、参考资料、QA、校对  │ │   预翻译/翻译内容校对 队列与缓存）     │
│ 批注、修订、统计、指派      │ │ LanguageTool（拼写/语法 QA）           │
└─────────────────────────────┘ │ LibreOffice / Aspose.Words（文档处理） │
                                └───────────────────────────────────────┘
```

---

## 3. 后端入口与配置

| 文件 | 作用 |
| --- | --- |
| `app/main.py` | 校验运行配置；调用 `ensure_runtime_schema()`；挂载 `auth`、主业务、术语库、参考资料、词汇表、校对和工具路由；初始化导入任务存储；可调大 anyio 线程池；提供 `/api/health` 和 `/api/app-version`；生产环境托管 `frontend/dist` |
| `app/config.py` | 管理 `DATABASE_URL`、连接池、PgBouncer 事务池模式、上传限制、导入/导出目录、Redis/ARQ、LibreOffice/Aspose、TM 向量、DeepSeek/OpenRouter、LanguageTool、JWT、CORS、日志级别等 |
| `app/database.py` | 创建 SQLAlchemy engine；配置连接池、`application_name`、时区或 PgBouncer `prepare_threshold=None`；提供 `SessionLocal`、`Base`、`get_db()` |
| `app/auth.py` | `passlib[bcrypt]` 密码哈希；`python-jose` JWT；角色 `super_admin/admin/user`；译者类型 `internal/external`；项目访问权限判断；权限依赖 `require_admin` / `require_resource_creator` / `require_business_manager`（管理员或内部译者） |
| `app/logging.py` | 后端日志格式与级别 |
| `app/services/schema_setup.py` | 启动时检查关键表/列和历史命名；必要时补齐部分运行时 schema |

关键运行时约束：

- `JWT_SECRET_KEY` 不能保留默认值 `change-me-in-production`，否则后端拒绝启动。
- 生产推荐通过 PgBouncer 事务池连接数据库，并设置 `DATABASE_PGBOUNCER_TRANSACTION_MODE=true`。
- `REDIS_URL` 未配置时部分缓存和队列能力会退回本地模式；生产建议配置 Redis。
- AI 修正与翻译内容校对至少需要配置 `DEEPSEEK_API_KEY` 或 `OPENROUTER_API_KEY`。
- 拼写/语法 QA 依赖可选的自托管 LanguageTool：`LANGUAGETOOL_BASE_URL`。
- 翻译内容校对的 Web 验证能力依赖可选的 `OPENROUTER_API_KEY`（Web 搜索 provider）。

---

## 4. 后端路由

### 4.1 认证 API（`app/routers/auth.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/auth/init` | 查询是否需要首次初始化管理员 |
| `POST` | `/api/auth/init` | 创建首个管理员并返回 JWT |
| `POST` | `/api/auth/login` | 登录 |
| `GET` | `/api/auth/me` | 获取当前用户 |
| `GET` | `/api/auth/users` | 用户列表 |
| `POST` | `/api/auth/register` | 管理员创建用户 |
| `PATCH` | `/api/auth/users/{user_id}` | 更新用户名、昵称、密码、译者类型或启用状态 |

### 4.2 主业务 API（`app/routers/api.py`）

所有主业务接口默认挂在 `/api` 下，并通过 `get_current_user` 要求登录。`/documents`、`/tm`、部分 `/termbase` 仍保留为隐藏兼容路径，新功能优先使用新命名。

| 分组 | 主要能力 / 路径 |
| --- | --- |
| 健康与版本 | `/api/health`、`/api/app-version`（在 `main.py`） |
| 数据看板 | `GET /api/analytics/dashboard?granularity=day\|month`；返回总览、趋势、语言对、来源分布、用户活跃及 LLM 模型用量 |
| 通知 | `GET /api/notifications`、`PATCH /api/notifications/read-all`、`PATCH /api/notifications/{id}/read` |
| 指派记录 | `GET /api/assignment-events`、`GET /api/projects/{project_id}/assignment-events` |
| 解析 | `POST /api/parser/slate`、`POST /api/parser/workspace`、`POST /api/parser/parse`、`GET /api/parser/formats` |
| 文件上传能力 | `GET /api/file-records/upload-capabilities` |
| 项目 | `GET/POST /api/projects`、`GET/PATCH/DELETE /api/projects/{id}`、`POST /api/projects/{id}/duplicate`、`POST /api/projects/{id}/source-document` |
| 项目工作流 | `GET /api/workflow-templates`、文件工作流 transition preview / transition |
| 项目指派 | `GET/PATCH /api/projects/{project_id}/assignments`、`PATCH /api/file-records/{file_record_id}/assignment`；项目指派支持按文件整篇授权或通过 `file_ranges` 指定 1-based 句段闭区间 |
| 项目资源与质量设置 | `GET/PATCH /api/projects/{project_id}/translation-memory-settings`、`term-base-settings`、`quality-qa-settings`；质量设置当前落地拼写/语法检查，其余规则保留配置位 |
| 项目文件 ZIP 导出 | `POST /api/projects/{project_id}/file-export-zip-tasks`、查询和下载导出任务 |
| 项目合并视图 | `GET/POST /api/projects/{project_id}/merge-views`、`GET/PATCH/DELETE /api/merge-views/{view_id}`、合并视图句段/QA/术语报告接口 |
| 任务文件 | `POST /api/file-records`、`GET /api/file-records`、`GET/DELETE /api/file-records/{id}`、`POST /api/file-records/{id}/duplicate` |
| 英文变体副本 | `POST /api/projects/{project_id}/file-records/{file_record_id}/english-variant-copy`；在中文→美式/英式英语任务之间自动判断方向并创建待复核副本；`british-english-copy` 为旧兼容接口 |
| 文件操作锁 | `POST/PATCH/DELETE /api/file-records/{id}/operation-lock`，避免导入、导出、预翻译等操作互相踩踏 |
| 句段分页 | `GET /api/file-records/{id}/segments`，支持分页、范围、状态、源文/译文搜索和模糊搜索，并返回文件工作流阶段进度 |
| 句段编辑 | `PUT /api/file-records/{id}/segments/{sentence_id}`、`PUT /api/file-records/{id}/segments`、源文编辑、拆分、合并、确认状态、全文替换；批量保存响应会回传最新状态统计和阶段进度 |
| 项目句段同步 | 文件级/项目级 `project-sync` 开关，支持同源句段异步同步；同步结果使用独立 `project_sync` 来源/统计桶，不再混入 TM 精确匹配 |
| 预览与定位 | `GET /api/file-records/{id}/preview`、句段 position 查询、changes 查询 |
| TM 候选与重匹配 | `GET /api/file-records/{id}/segments/{segment_ref}/tm-candidates`、`POST /api/file-records/{id}/rematch`、`PATCH /api/file-records/{id}/bindings` |
| 保存到 TM | `GET /api/file-records/{id}/save-to-tm/stats`、`POST /api/file-records/{id}/save-to-tm` |
| 预翻译任务 | `POST /api/projects/{project_id}/pretranslation-runs`、`GET /api/pretranslation-runs/{run_id}`、active 查询、取消 |
| AI 修正 | `POST /api/file-records/{id}/llm-translate`，SSE 事件包含 start / segment / error / complete |
| 翻译规则 | `GET/POST/PUT/DELETE /api/guideline-templates*`，模板存入 `prompt_templates/translation_guidelines/` |
| 术语抽取 | `POST /api/file-records/{id}/term-extraction`、`POST /api/file-records/{id}/term-extraction/save` |
| 术语 QA | 项目/文件/合并视图生成术语报告；报告查询、忽略项、XLSX 导出 |
| 拼写语法 QA | `POST /api/file-records/{id}/qa-checks/spelling-grammar`、QA 结果查询/保存/导出、忽略项 |
| 翻译内容校对 | 文件/合并视图建任务：`POST /api/file-records/{id}/translation-review-tasks`、`POST /api/merge-views/{view_id}/translation-review-tasks`；报告查询、单项 apply/restore/reject、批量 apply/undo、忽略项、重跑、DOCX/XLSX 导出（详见 4.7） |
| 问题标记 | `GET/POST /api/projects/{project_id}/issue-markers`、`PATCH/DELETE /api/issue-markers/{id}` |
| 文档统计 | `POST /api/projects/{project_id}/document-statistics`、报告列表和详情 |
| 修订 | `GET /api/file-records/{id}/revisions`、显示设置、单条接受/拒绝、批量接受/拒绝 |
| 批注 | `GET/POST /api/file-records/{id}/comments`、`PATCH/DELETE /api/comments/{id}`、`POST /api/comments/{id}/replies` |
| 文件导出 | 同步导出、异步导出任务、导出选项、原格式/双语/TMX/XLIFF 等 |
| TM 管理 | `/api/translation-memory/collections*`、entries、batch、merge、append、import、preview-sdltm、同步/异步 export；`append` 将一个或多个来源库追加到同语言对的现有目标库，支持保留目标译文或来源覆盖 |
| 旧术语接口 | `/api/termbase/*` 供历史工作台术语匹配路径兼容 |

### 4.3 译后检查术语库 API（`app/routers/term_base.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET/POST` | `/api/term-bases` | 术语库列表 / 新建 |
| `GET/PUT/DELETE` | `/api/term-bases/{id}` | 术语库详情 / 更新 / 删除 |
| `POST` | `/api/term-bases/merge` | 合并语言对一致的术语库 |
| `POST` | `/api/term-bases/import-xlsx` | XLSX 导入术语，支持导入任务状态 |
| `POST` | `/api/term-bases/{id}/entries/conflicts` | 批量导入前冲突检查 |
| `POST` | `/api/term-bases/{id}/entries/batch` | 批量保存术语条目 |
| `GET/POST` | `/api/term-bases/{id}/entries` | 条目分页查询 / 新增 |
| `PUT/DELETE` | `/api/term-entries/{id}` | 更新 / 删除术语条目 |
| `GET` | `/api/term-bases/{id}/export-xlsx` | 同步导出 XLSX |
| `POST/GET` | `/api/term-bases/{id}/exports`、`/api/term-bases/export-tasks/{task_id}` | 异步导出、查询、取消、下载 |

### 4.4 AI 预翻译词汇表 API（`app/routers/glossary_base.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET/POST` | `/api/glossary-bases` | 词汇表列表 / 新建 |
| `GET/PUT/DELETE` | `/api/glossary-bases/{id}` | 词汇表详情 / 更新 / 删除 |
| `POST` | `/api/glossary-bases/import-xlsx` | XLSX 导入词条 |
| `GET/POST` | `/api/glossary-bases/{id}/entries` | 词条分页查询 / 新增 |
| `PUT/DELETE` | `/api/glossary-entries/{id}` | 更新 / 删除词条 |
| `GET` | `/api/glossary-bases/{id}/export-xlsx` | 同步导出 XLSX |
| `POST/GET` | `/api/glossary-bases/{id}/exports`、`/api/glossary-bases/export-tasks/{task_id}` | 异步导出、查询、取消、下载 |

术语库偏向译后检查和一致性 QA；词汇表偏向 AI 预翻译，在命中原文后注入 LLM 上下文。

### 4.5 参考资料 API（`app/routers/reference.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/reference/file-records/{id}/upload` | 上传参考资料，按文件记录归档 |
| `POST` | `/api/reference/file-records/{id}/analyze` | 解析/分类/对齐参考资料 |
| `GET` | `/api/reference/file-records/{id}/analyze/progress` | 分析进度 |
| `GET` | `/api/reference/file-records/{id}/profile` | 参考资料分析画像 |
| `GET` | `/api/reference/file-records/{id}/files` | 参考文件列表 |
| `POST` | `/api/reference/file-records/{id}/match` | 对当前任务进行参考匹配 |
| `GET` | `/api/reference/file-records/{id}/match-result` | 最近一次匹配结果 |
| `POST` | `/api/reference/file-records/{id}/apply` | 将参考匹配应用到句段 |
| `GET` | `/api/reference/file-records/{id}/terminology` | 从参考资料抽取术语 |
| `GET` | `/api/reference/file-records/{id}/tm` | 从参考资料抽取双语句对 |
| `POST` | `/api/reference/file-records/{id}/ai-translate` | 基于参考资料的 AI 翻译 |
| `DELETE/PATCH` | `/api/reference/files/{file_id}` | 删除参考文件 / 调整角色 |

### 4.6 通用工具 API（`app/routers/tools.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/tools/quote-convert` | 登录用户上传文件并转换引号宽度/形状；支持 TXT、Markdown、SRT、RTF、DOCX、XLSX、PPTX、HTML/HTM，单文件上限 50 MB |

该工具是独立文件转换能力，不进入项目、任务、句段或 TM 流程，也不写数据库。前端入口为 `/tools/quote-converter`。

### 4.7 多语种 Excel 校对 API（`app/routers/proofreading.py`）

校对工作流面向“表格型 XLSX”：用户上传一个含原文列与多语种译文列的工作簿，显式映射列后按目标语言生成统一校对版。所有接口要求 `require_business_manager`（管理员或内部译者），且项目 `workflow_template_id` 必须为 `proofread`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/projects/{project_id}/proofreading/preview` | 上传 `.xlsx` 预览工作表、表头行、列角色与语言建议，返回 `preview_token` |
| `POST` | `/api/projects/{project_id}/proofreading-batches` | 基于预览令牌和列映射创建校对批次，按目标语言生成 FileRecord/Segment 与基线 |
| `GET` | `/api/projects/{project_id}/proofreading-batches` | 项目下校对批次列表 |
| `GET` | `/api/proofreading-batches/{batch_id}` | 批次详情（含列绑定与统计） |
| `POST` | `/api/proofreading-batches/{batch_id}/generate` | 排队 LLM 校对（后台任务；支持提示词与模型选择，不走 TM/词汇表） |
| `POST` | `/api/proofreading-batches/{batch_id}/cancel` | 取消进行中的 LLM 校对（`queued` 立即结束；`running` 协作退出，已写入句段保留） |
| `POST` | `/api/proofreading-batches/{batch_id}/exports` | 排队合并 Excel 生成（后台任务） |
| `GET` | `/api/proofreading-batches/{batch_id}/exports/latest` | 下载合并后的校对版 Excel |
| `GET` | `/api/file-records/{file_record_id}/proofreading-baselines` | 工作台读取该文件的校对基线（原译文、单元格引用），用于校对前后对比 |

### 4.8 翻译内容校对 API（`app/routers/api.py` 内 `translation-review-*`）

基于项目规则文件（`projects.translation_rules`）+ LLM 的统一内容检查。规则文件为纯文本/Markdown，检查时把规则 + 批次句段一起喂给 LLM，由模型判断违规类别并返回问题列表，程序层负责锚点定位、去重、落库和应用/撤销。报告同时支持可选的 Web 验证（Web 搜索复核）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/file-records/{file_record_id}/translation-review-tasks` | 基于文件创建校对任务（异步 ARQ） |
| `POST` | `/api/merge-views/{view_id}/translation-review-tasks` | 基于合并视图创建校对任务 |
| `GET` | `/api/file-records/{file_record_id}/translation-review-reports` | 文件级校对报告列表 |
| `GET` | `/api/merge-views/{view_id}/translation-review-reports` | 合并视图级校对报告列表 |
| `GET` | `/api/translation-review-tasks/{task_id}` | 校对任务状态 |
| `GET` | `/api/translation-review-reports/{report_id}` | 报告详情（含问题项） |
| `POST` | `/api/translation-review-reports/{report_id}/rerun` | 重跑报告 |
| `POST` | `/api/translation-review-report-items/{item_id}/apply` | 应用单项建议到句段 |
| `POST` | `/api/translation-review-report-items/{item_id}/restore` | 撤销单项应用 |
| `POST` | `/api/translation-review-report-items/{item_id}/reject` | 驳回单项 |
| `PATCH` | `/api/translation-review-report-items/ignore` | 批量忽略/取消忽略 |
| `POST` | `/api/translation-review-reports/{report_id}/apply-batch` | 批量应用 |
| `POST` | `/api/translation-review-reports/{report_id}/undo-batch` | 批量撤销 |
| `GET` | `/api/translation-review-reports/{report_id}/export-docx` | 导出 DOCX 报告 |
| `GET` | `/api/translation-review-reports/{report_id}/export-xlsx` | 导出 XLSX 报告 |

> 多语种 Excel 校对（4.7）也复用 `translation_review_reports` / `translation_review_report_items` 落库校对结果，其 `report_mode='proofread_generate'`、`scope='proofreading_batch'`，并通过 `proofreading_batch_id` 关联批次。

---

## 5. 数据模型

当前 ORM 主体在 `app/models.py`，主键已统一为 UUID，数据库默认值由 `UUID_SQL_DEFAULT` 表达式生成。

| 表 / 模型 | 说明 |
| --- | --- |
| `projects` / `Project` | 翻译项目，含语言对、状态、截止时间、访问级别、创建人、翻译规则、`workflow_template_id`（`custom`/`proofread` 等工作流模板）、默认 TM/术语/词汇表配置 |
| `project_workflow_steps` / `ProjectWorkflowStep` | 项目自定义工作流步骤 |
| `project_merge_views` / `ProjectMergeView` | 项目内多文件合并工作台视图 |
| `file_records` / `FileRecord` | 项目下任务文件，保存源文件、状态、语言对、解析选项、绑定资源、TM 检索范围、操作锁和指派信息 |
| `segments` / `Segment` | 句段，保存源文/显示文本/译文、状态、匹配来源、结构与显示顺序、同步来源、工作流步骤及 LLM provider/model 信息 |
| `segment_revisions` / `SegmentRevision` | 人工或 LLM 写回生成的修改快照，支持 pending / accepted / rejected |
| `revision_display_settings` / `RevisionDisplaySetting` | 修订显示偏好 |
| `segment_comments` / `SegmentComment` | 批注与回复，支持句段锚点或选区锚点、open / resolved 状态 |
| `issue_markers` / `IssueMarker` | 项目/文件级问题标记 |
| `segment_qa_issues` / `SegmentQAIssue` | 拼写/语法等 QA 问题明细 |
| `term_qa_reports` / `TermQAReport` | 术语 QA 报告 |
| `term_qa_report_items` / `TermQAReportItem` | 术语 QA 报告项 |
| `translation_review_reports` / `TranslationReviewReport` | 翻译内容校对报告，支持 file / merge_view / proofreading_batch 等范围，含 `report_mode`、`proofreading_batch_id`、Web 验证 provider 与统计 |
| `translation_review_report_items` / `TranslationReviewReportItem` | 校对问题项，含分类、严重度、锚点定位、建议值、置信度、应用状态与忽略信息 |
| `translation_review_agent_runs` / `TranslationReviewAgentRun` | 校对过程中的 Agent 运行记录（含 Web 验证步骤） |
| `proofreading_batches` / `ProofreadingBatch` | 多语种 Excel 校对批次，聚合列映射、生成状态、统计与导出状态 |
| `proofreading_column_bindings` / `ProofreadingColumnBinding` | 批次内列映射：原文列、译文列、输出列、目标语言，绑定到 FileRecord |
| `proofreading_segment_baselines` / `ProofreadingSegmentBaseline` | 校对不可变基线：句段、单元格引用与原译文，用于“校对前 vs 校对后”对比与导出 |
| `document_statistics_reports` / `DocumentStatisticsReport` | 文档统计报告 |
| `document_statistics_report_items` / `DocumentStatisticsReportItem` | 文档统计明细 |
| `users` / `User` | 用户账号，含昵称、角色、译者类型、启用状态 |
| `project_assignments` / `ProjectAssignment` | 项目指派记录 |
| `file_assignments` / `FileAssignment` | 文件任务指派记录，绑定 `(file_record, workflow_step, assignee)`，可用 `segment_range_start/end` 限定句段范围；空范围表示整文件 |
| `assignment_events` / `AssignmentEvent` | 指派/授权/取消操作流水 |
| `notifications` / `Notification` | 用户通知 |
| `memory_bases` / `TMCollection` | TM 记忆库分组，按语言对管理；`entry_count` 由数据库触发器增量维护 |
| `memory_entries` / `TranslationMemory` | TM 条目，含 `source_hash`、归一化字段、语言对、创建者、pg_trgm 和 pgvector 信息 |
| `memory_entry_search` | 大规模 TM 模糊检索投影，只保留召回所需字段并按检索字段变化条件同步 |
| `auto_tm_outbox` / `AutoTMOutbox` | 自动同步到 TM 的待处理队列 |
| `auto_tm_rematch_queue` / `AutoTMRematchQueue` | TM 变更后自动重匹配队列 |
| `file_segment_stats` / `FileSegmentStats` | 文件级句段统计，由语句级触发器维护 total、project_sync、exact、fuzzy、none、confirmed 和空译文数量 |
| `project_segment_sync_outbox` / `ProjectSegmentSyncOutbox` | 项目同源句段同步队列，按项目、语言对和 `source_hash` 合并去重 |
| `term_bases` / `TermBase` | 译后检查术语库；`entry_count` 由数据库触发器增量维护 |
| `term_entries` / `TermEntry` | 术语条目，含归一化源术语、目标术语、创建者 |
| `glossary_bases` / `GlossaryBase` | AI 预翻译词汇表 |
| `glossary_entries` / `GlossaryEntry` | 词汇表词条，供 LLM 上下文注入 |
| `reference_profiles` / `ReferenceProfile` | 参考资料分析画像、匹配结果和应用状态 |
| `reference_files` / `ReferenceFile` | 参考资料文件元数据 |
| `file_export_tasks` / `FileExportTask` | 异步文件导出任务 |
| `pretranslation_runs` / `PretranslationRun` | 项目级预翻译运行批次 |
| `pretranslation_tasks` / `PretranslationTask` | 单文件预翻译任务状态 |
| `translation_metric_events` / `TranslationMetricEvent` | 翻译/AI 使用量指标事件 |
| `user_activity_daily` / `UserActivityDaily` | 用户日活统计 |

> 旧命名 `tm_collections` / `translation_memory` 已迁移为 `memory_bases` / `memory_entries`；旧术语接口里的 `termbase_collections` / `terms` 仅作为历史兼容概念。

---

## 6. 服务层职责

| 模块 | 职责 |
| --- | --- |
| `task_file_service.py` | 任务文件统一入口；识别格式；Word 走 DOC/DOCX 专用流程；其它格式走 adapters；生成句段、预览 HTML、匹配统计和译后导出 |
| `document_workspace.py` | DOCX 深度解析：正文、表格、页眉页脚、脚注尾注、文本框、编号、字段、OMML 数学公式、Word 批注；支持解析选项；解析时保留 `source_layout_text` 供版式换行还原 |
| `document_exporter.py` | DOCX 译后回写、保留排版双语导出、普通译后导出；译文换行写回为 Word 原生 `<w:br/>` 或表格单元格段落结构 |
| `document_storage.py` | 源文件落盘、读取、删除，默认目录 `data/file_records/` |
| `file_record_service.py` | 创建任务与句段、分页加载、状态/进度计算、批量更新、LLM 写回、删除任务 |
| `segment_status.py` | 统一句段状态桶判定；将项目同步 `project_sync` 与 TM `exact` / `fuzzy` 明确区分 |
| `file_operation_lock_service.py` | 文件级操作锁，保护导入、预翻译、导出等长任务 |
| `file_export_queue.py` | 单文件异步导出任务 |
| `project_file_export_zip_queue.py` | 项目多文件 ZIP 导出任务 |
| `import_task_storage.py` / `import_task_state.py` | 导入预览暂存、状态持久化、取消和清理 |
| `resource_export_queue.py` | TM/术语库/词汇表资源异步导出 |
| `matcher.py` | TM 匹配：`source_hash` 精确匹配、`pg_trgm` 模糊召回、字符串重排、pgvector 语义候选融合 |
| `tm_vector.py` | 本地确定性 embedding、向量维度、SQL 字面量、可用性标记与同步 |
| `translation_memory_service.py` | 批量 upsert TM 条目和自动同步入口 |
| `tm_importer.py` | XLSX / SDLTM 导入 TM，写入语言对、创建者、归一化字段和向量 |
| `term_importer.py` / `term_entry_service.py` | 术语 XLSX 导入、冲突检测、批量保存 |
| `glossary_importer.py` / `glossary_matcher.py` | 词汇表导入和 LLM 上下文命中 |
| `term_matcher.py` | 工作台术语命中、非重叠匹配和文本包含判断 |
| `term_extraction_service.py` | 从任务文件中抽取候选术语并保存到术语库 |
| `revision_service.py` / `revision_settings_service.py` | 修改快照、接受/拒绝、批量处理和显示设置 |
| `comment_service.py` | 批注列表、新建、编辑、删除、回复、用户信息序列化 |
| `guideline_repository.py` | 管理可复用 AI 翻译规则模板，导入 `.md` / `.txt` 后统一保存为 UTF-8 Markdown |
| `llm_service.py` | DeepSeek / OpenRouter provider 选择、fallback、并发、重试、批量提示词、规则注入、数字/符号/数学占位符/版式换行保护 |
| `spelling_grammar_qa.py` | LanguageTool 拼写/语法检查、问题归一化 |
| `issue_marker_service.py` | 问题标记的创建、更新、关闭 |
| `document_statistics.py` | Word 文档统计；DOCX 默认走 OpenXML Word-like 口径，LibreOffice 主要保留给 `.doc` 转 `.docx` 和兜底 |
| `document_match_analysis.py` | 文档内部匹配和重复统计辅助 |
| `document_repetition_statistics.py` | 重复句段统计 |
| `analytics_service.py` | 看板总览、日/月趋势、语言对、来源分布、用户活跃、LLM provider/model 处理量及事件回填 |
| `notification_service.py` | 通知创建、读取、序列化 |
| `merge_view_service.py` | 项目合并视图的创建、分页句段聚合和定位 |
| `project_segment_sync.py` / `project_sync_outbox.py` | 项目内同源句段同步、来源追踪、确认后入队、按 hash 合并及 worker 消费 |
| `english_variant_converter.py` / `english_variant_copy_service.py` | 英美拼写/措辞转换，保留 HTML 结构并创建反向英语地区变体任务副本 |
| `automatic_numbering.py` | Word 自动编号文本映射和回写辅助 |
| `language_pairs.py` / `language_detection.py` | 语言别名规范化、语言对校验、上传语言检测 |
| `normalizer.py` | 文本归一化、匹配文本归一化、hash 构造 |
| `cache.py` | Redis 可选缓存，未配置时回退进程内存 |
| `libreoffice_service.py` | DOC 转 DOCX 和 Office 转换能力 |
| `quote_converter.py` | 引号宽度/形状转换；按文件类型处理纯文本、DOCX、XLSX、PPTX 和 HTML，供 `/api/tools/quote-convert` 调用 |
| `export_settings/*` | DOCX 导出样式提取、直接样式编辑、样式调整和渲染；通过 `style_export_integration.py` 接入文件导出队列 |
| `reference_analyzer/*` | 参考资料解析、分类、相似度、对齐、LLM 辅助、进度记录和服务编排 |
| `translation_review/*` | 翻译内容校对：`service.py`（建报告/批次 LLM 检查/应用撤销/序列化/ARQ 入口）、`agent_runner.py`（Agent 编排）、`checker.py`（锚点定位/去重）、`llm_gate.py`（LLM 调用并发闸门）、`payload.py`（批次组装）、`program_rules/*`（规则解析）、`prompts/*`（提示词）、`web_verify/*`（Web 搜索验证：base/noop/openrouter/custom） |
| `proofreading.py` | 多语种 Excel 校对批次：工作簿预览、列映射校验、按目标语言生成 FileRecord/Segment 与基线、LLM 校对生成、合并 Excel 导出（插列 + 复制样式） |

`beautifulsoup4`（导入名 `bs4`）的当前依赖边界：

- 仅 `app/services/quote_converter.py` 使用，具体位于 HTML/HTM 引号转换分支 `_convert_html()`。
- `BeautifulSoup` 用于解析 HTML 并遍历文本节点，`Comment` 用于跳过注释，`NavigableString` 用于安全替换节点；转换弯引号时还会创建带字体样式的 `<span>`。
- 主任务 HTML 解析适配器和 `language_detection.py` 均不依赖 `bs4`；前者使用适配器自身逻辑，后者使用标准库 `HTMLParser`。
- 因此 `requirements.txt` 中的 `beautifulsoup4>=4.12,<5.0` 是引号转换工具的直接运行依赖，不是 FastAPI、参考资料分析或通用文件解析的基础依赖。
- 当前 HTML 实现按文本节点分别调用引号状态机；若一对引号横跨 `<b>`、`<span>` 等标签，后半个引号可能被重新判定为左引号。这是合入代码的已知测试缺口，不是 `bs4` 依赖本身的问题。

文档统计口径补充：

- DOCX 统计默认采用纯 OpenXML 解析，不启动 LibreOffice；统计正文和表格正文中的可见文本。
- 该口径会排除文本框、删除修订、隐藏文本、页眉页脚等非主体内容，避免把不应计入 Word-like 正文字数的内容混入统计。
- 统计结果新增结构数量字段：图片数、去重图片数、内嵌图片数、浮动图片数、外链图片数、图表数、SmartArt 数。
- `.doc` 文件仍先通过 LibreOffice 转为 `.docx`，再进入同一套 OpenXML 统计流程；转换或解析失败时才使用兜底统计或返回不可用。

---

## 7. 多格式解析与导出

适配器系统位于 `app/services/adapters/`，围绕 `FormatAdapter`、`AdapterRegistry`、`DocumentAST`、`Segment`、`ParseResult` 工作。`__init__.py` 当前默认注册：

```text
txt, docx, xlsx, pdf, pptx, dita, svg, yaml, json, php, html,
properties, po, strings, markdown, srt, csv, sdlxliff, txml,
dxf, zip, idml, mif, rar
```

`quote_converter.py` 虽然同样处理多种文件格式，但属于 `/api/tools` 下的独立字节转换工具，不经过上述任务适配器注册表，也不会生成项目句段。

当前任务上传入口实际开放格式以 `task_file_service.get_supported_task_extensions()` 和前端 `src/constants/taskFiles.ts` 为准：

```text
.doc, .docx
.pptx, .xlsx
.txt, .dat, .csv
.html, .htm, .md, .markdown
.json, .yaml, .yml, .php, .properties
.po, .pot, .strings, .srt
.dita, .ditamap, .xml, .svg
.sdlxliff, .txml
.dxf, .idml, .mif
.zip
```

说明：

- 代码里有 `pdf_adapter.py` 和 `rar_adapter.py`，但当前上传白名单没有开放 `.pdf` / `.rar`。
- `.doc` 上传会通过 LibreOffice 转为 `.docx` 后进入 Word 解析流程。
- `.pptx`、`.xlsx` 当前已开放上传，并支持原格式写回导出。
- `.zip` 会递归解析包内支持格式，按内部文件回写导出。
- DITA/XML 的“内联元素不拆分”以 `<p>` 等文本块为边界；`<tgroup>/<tbody>` 或专用化产生的未知结构容器会递归保留其后代块级节点，不能把整张 `<table>` 聚合成一个句段。
- 导出选项包括 `original`、`bilingual`、`bilingual_docx`、`bilingual_docx_layout_source_first`、`bilingual_docx_layout_target_first`、`bilingual_txt`、`tmx`、`xliff`、`xliff2`，不同扩展名支持集由 `export_formats.py` 控制。

### 7.1 Word 句段换行与版式还原

DOCX 解析、预翻译、编辑和导出对换行采用“双文本轨道”：

- `source_text` 继续保存规范化文本，用于 `source_hash`、TM 精确/模糊匹配、搜索、去重和历史兼容，不把 Word 版式换行并入匹配文本。
- `display_text` 用于工作台展示；新解析结果同时携带 `source_layout_text`，保留普通 `w:br` 和表格单元格多段落合并产生的 `\n`。
- 旧数据没有 `source_layout_text` 时，运行时可从 `display_text` 回退计算，避免引入数据库迁移。
- LLM 提示优先使用版式原文；真实换行会编码为 `⟦LB_1⟧`、`⟦LB_2⟧` 等不可翻译占位符，写回前还原为普通 `\n`。
- LLM 校验会检查原文版式换行数量，模型删除换行时触发重试或错误，避免预翻译吞掉 Word 单元格内的换行。
- 前端译文编辑统一保存普通 `\n`；`SegmentEditorRow.vue` 支持插入换行按钮、`Shift+Enter` 和 `Ctrl/Cmd+Enter`。
- DOCX 导出不能把 `\n` 直接写入 `<w:t>`；普通软换行写成 `<w:br/>`，表格单元格原本跨多个 `<w:p>` 的场景优先按译文行分配回原段落，多余行克隆最后一个段落样式。

---

## 8. 前端模块

### 8.1 技术栈

- Vue 3 + `<script setup>` + TypeScript
- Vue Router 4：history 模式，登录/管理员/外部译者守卫
- Pinia：登录态、任务、工作台句段、批注、外壳状态、偏好设置
- Axios：`src/api/http.ts` 统一 `baseURL=/api`，请求拦截注入 JWT，响应拦截显示错误 toast
- vue-i18n：中文和英文文案集中在 `src/locales/`
- lucide-vue-next：导航、按钮和工具图标
- Naive UI + ECharts / vue-echarts：数据看板控件、主题和图表；看板路由按需加载，避免拖慢普通页面首屏
- Playwright：前端 E2E 和并发场景测试

### 8.2 路由与页面

| Path | 组件 | 说明 |
| --- | --- | --- |
| `/login` | `LoginView.vue` | 登录 / 首次初始化管理员 |
| `/` | `AppLayout.vue` | 应用壳层，默认跳转项目列表或外部译者任务页 |
| `/dashboard` | `DashboardView.vue` | 数据看板，管理员/内部用户使用；外部译者会被拦截 |
| `/projects` | `ProjectListView.vue` | 项目列表、创建项目、进度概览 |
| `/projects/:id` | `ProjectDetailView.vue` | 项目详情、上传文档、指派、统计、预翻译、英美式英语副本、多语种校对、文件列表 |
| `/tasks` | `TaskListView.vue` | 我的任务、直接上传任务文件 |
| `/tasks/:id` | `WorkbenchView.vue` | 翻译工作台：编辑、预览、TM、术语、词汇表、参考资料、QA、校对、批注、历史、导出 |
| `/tasks/:id/focus` | `WorkbenchView.vue` | 独立专注工作台 |
| `/merge/:viewId/focus` | `WorkbenchView.vue` | 合并视图独立工作台 |
| `/tm` | `TMManagementView.vue` | 记忆库列表、创建、导入、合并为新库、追加到已有库、导出 |
| `/tm/:id` | `TMCollectionEditView.vue` | 记忆库详情、条目维护、导入导出 |
| `/term-base` | `TermBaseView.vue` | 译后检查术语库列表、创建、导入、合并 |
| `/term-base/:id` | `TermBaseEditView.vue` | 术语库详情、条目维护、导入导出 |
| `/translation-rules` | `TranslationRulesView.vue` | 可复用 AI 翻译规则模板 |
| `/glossary` | `GlossaryBaseView.vue` | AI 预翻译词汇表列表、创建、导入 |
| `/glossary/:id` | `GlossaryBaseEditView.vue` | 词汇表详情、词条维护、导入导出 |
| `/tools/quote-converter` | `QuoteConverterView.vue` | 独立引号转换工具；上传文件后直接下载转换结果 |
| `/assignment-events` | `AssignmentEventsView.vue` | 指派/授权/取消记录，仅管理员 |
| `/users` | `UserManagementView.vue` | 用户管理，仅管理员 |

路由守卫逻辑：

- 启动时 `auth.bootstrap()` 先查 `/auth/init`，再用本地 token 调 `/auth/me` 恢复会话。
- 未登录访问受保护页面会跳转 `/login`。
- `requiresAdmin` 页面只允许 `super_admin` / `admin`。
- 外部译者默认进 `/tasks`，并被阻止进入 `/dashboard`。

### 8.3 Store

| Store | 职责 |
| --- | --- |
| `auth.ts` | token、当前用户、初始化状态、登录、初始化管理员、用户注册、角色/译者类型判断 |
| `task.ts` | 任务列表、上传进度、直接上传任务文件、删除任务 |
| `segment.ts` | 工作台文件详情、句段分页、预览、自动保存、实时阶段进度、LLM SSE、修订、导出、QA/术语/校对等工作台状态 |
| `comment.ts` | 批注加载、轮询刷新、新建、回复、更新、删除、活动批注与草稿锚点 |
| `shell.ts` | 应用壳层状态、最近访问项等 |
| `preferences.ts` | 语言和主题偏好，本地存储 |

### 8.4 关键组件

| 组件 | 职责 |
| --- | --- |
| `DataTable.vue` / `Pagination.vue` | 资源列表和分页 |
| `VirtualList.vue` | 工作台当前页句段虚拟滚动 |
| `SegmentEditorRow.vue` | 单句段编辑、状态、术语/QA/修订提示；译文编辑支持插入换行按钮、`Shift+Enter` 和 `Ctrl/Cmd+Enter` 保存为 `\n` |
| `PreviewPanel.vue` / `SplitPreviewPanel.vue` | 原文/译文 HTML 预览、句段定位、批注选区锚点 |
| `ReferencePanel.vue` | 参考资料上传、分析、匹配、应用 |
| `TMMatchPanel.vue` / `WorkbenchMatchPanel.vue` | TM 候选与差异信息 |
| `WorkbenchTermsPanel.vue` | 术语库选择与命中展示 |
| `NotesPanel.vue` / `FloatingCommentButton.vue` | 批注线程、回复、解决 |
| `WorkbenchHistoryPanel.vue` | 修改快照查看、接受/拒绝 |
| `RevisionSettingsDialog.vue` | 修订显示设置 |
| `IssueMarkerDialog.vue` | 问题标记创建/编辑 |
| `TermExtractionDialog.vue` | 术语抽取结果保存 |
| `ResourceImportPanel.vue` / `ResourceImportDialog.vue` | TM / 术语 / 词汇表导入 |
| `ResourceDetailPage.vue` | TM/术语/词汇表详情页通用布局 |
| `PreTranslateDialog.vue` | 项目文件批量预处理：TM 重匹配、LLM 修正、词汇表/术语绑定 |
| `ProofreadingPanel.vue` | 多语种 Excel 校对：上传预览、列与语言映射、创建批次、启动 LLM 校对、轮询进度、生成并下载合并 Excel |
| `WorkflowProgressSummary.vue` | 项目/文件工作流进度概览；项目页显示总流程，工作台底栏显示当前阶段百分比与已完成/总句段数 |
| `AppUpdatePrompt.vue` | 前端版本更新提示 |

---

## 9. 数据库

推荐 PostgreSQL 14+，生产镜像使用 `pgvector/pgvector:pg17`。必须启用：

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;
```

### 9.1 初始化与迁移

新库推荐执行：

```powershell
psql -U postgres -d tm_demo -f scripts/init_db.sql
```

Docker 生产环境由 `docker-compose.prod.yml` 完成：

- `postgres` 首次启动挂载 `scripts/init_db.sql`、`scripts/create_reference_profiles.sql` 等初始化脚本。
- `db-migrate` 每次启动执行 `scripts/run_migrations.sh`，按文件名顺序运行 `scripts/migrations/*.sql`。
- 当前幂等迁移链已覆盖 `0001`—`0023`，主要包括：句段 trigram 与稳定顺序索引、项目合并视图、修订显示设置、分段指派范围、翻译规则、资源创建者、TMX 元数据、pgvector、Auto-TM、TM 检索投影、参考资料同步、句段元数据、文件级句段统计、项目同步 outbox、TM 检索范围、TM/术语库持久化条目数、LLM 模型看板索引、文件译后文件名字段，以及多语种 Excel 校对工作流（`0023`：`projects.workflow_template_id`、`proofreading_batches`、`proofreading_column_bindings`、`proofreading_segment_baselines` 与校对报告扩展列）。
- 目录中目前同时存在两组 `0005` 和两组 `0021` 文件；部署脚本按完整文件名排序，并在每次启动时重新执行全部幂等脚本，因此两组文件都会独立执行。新增迁移不得仅凭数字前缀判断顺序，也必须保持可重复执行。

历史库升级时仍可能需要按现场状态执行 `scripts/add_*.sql`、`scripts/create_*.sql`、`scripts/rename_translation_memory_tables.sql`、`scripts/migrate_primary_keys_to_uuid.sql` 等补丁。

### 9.2 关键索引与性能约定

- `memory_entries.source_hash`：精确匹配。
- `memory_entries.source_normalized`：归一化精确和模糊匹配。
- `memory_entries.source_text/source_normalized`：GIN + `gin_trgm_ops` 模糊召回。
- `memory_entries.source_embedding`：pgvector 语义召回，配合 `source_embedding_version`。
- `memory_entry_search`：面向大规模 TM 的轻量检索投影；触发器仅在原文、语言对、所属库或 hash 等检索字段变化时重建投影，降低写放大。
- `memory_bases.entry_count`、`term_bases.entry_count`：语句级触发器维护资源条目数，避免资源列表对大表实时 `COUNT + GROUP BY`。
- `segments(file_record_id, display_index)` 与源结构/`sequence_index`：工作台稳定分页和原格式导出顺序。
- `segments.source_text/display_text/target_text`：trigram 搜索。
- `segments(updated_at, llm_model) WHERE source='llm'`：看板按时间和模型聚合 MT 句段。
- `file_segment_stats`：以触发器增量维护文件状态统计，确认、轮询和进度计算不再重复全文件聚合。
- `project_segment_sync_outbox(status, last_enqueued_at)`：项目重复句段同步 worker 的待办扫描。
- `segment_revisions(file_record_id/segment_id/status)`、`segment_comments(file_record_id/segment_id/parent_id)`：工作台协作加载。
- `translation_review_reports(scope, created_at)`、`...(proofreading_batch_id)`、`translation_review_report_items(report_id, sentence_id)` 与 `...(report_id, file_order, block_index, row_index, cell_index, sequence_index, sentence_id, category_index)`：校对报告分页与排序。
- `proofreading_batches(project_id/status/created_by_id/created_at)`、`proofreading_column_bindings(batch_id/file_record_id)`、`proofreading_segment_baselines(batch_id/binding_id/segment_id)`：校对批次与基线查询。
- `project_assignments`、`file_assignments`、`assignment_events`、`notifications`：项目权限和通知查询；`file_assignments.segment_range_start/end` 用于外部译者分段可见/可写判断。

---

## 10. 配置与环境变量

`.env.example` 当前主要配置分组：

```env
# 数据库
DATABASE_URL=postgresql+psycopg://tm_user:tm123456@localhost:5432/tm_demo
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20
DATABASE_POOL_TIMEOUT=60
DATABASE_POOL_RECYCLE=1800

# 导入预览与批次
TERM_IMPORT_PREVIEW_MAX_SCAN_ROWS=5000
RESOURCE_IMPORT_PREVIEW_MAX_SCAN_ROWS=1000
RESOURCE_IMPORT_BATCH_SIZE=1000

# 缓存与导入队列
REDIS_URL=redis://127.0.0.1:6379/0
IMPORT_QUEUE_BACKEND=local
ARQ_MAX_JOBS=1
ARQ_IMPORT_MAX_JOBS=0
ARQ_MAINTENANCE_MAX_JOBS=0
ARQ_AUTO_TM_MAX_JOBS=0
ARQ_SEGMENT_SYNC_MAX_JOBS=0
ARQ_PRETRANSLATION_MAX_JOBS=0
ARQ_TRANSLATION_REVIEW_MAX_JOBS=0
PRETRANSLATION_RUN_FILE_CONCURRENCY=2
AUTO_TM_OUTBOX_MAX_BATCHES_PER_RUN=5
AUTO_TM_REMATCH_MAX_FILES_PER_RUN=1

# 文档处理
ASPOSE_WORDS_LICENSE_PATH=
LIBREOFFICE_SOFFICE_PATH=
LIBREOFFICE_PYTHON_PATH=
LIBREOFFICE_TIMEOUT_SECONDS=60

# TM 向量检索
TM_VECTOR_ENABLED=true
TM_VECTOR_DIMENSIONS=128
TM_VECTOR_CANDIDATE_LIMIT=6
TM_VECTOR_SIMILARITY_FLOOR=0.45
TM_VECTOR_WEIGHT=0.35

# LLM 服务
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=google/gemini-3.5-flash
LLM_TIMEOUT_SECONDS=60
LLM_STALL_TIMEOUT_SECONDS=120
LLM_MAX_CONCURRENCY=20
LLM_TEMPERATURE=0.2
LLM_RETRY_ATTEMPTS_PER_PROVIDER=2

# LanguageTool QA
LANGUAGETOOL_BASE_URL=http://languagetool:8010/v2
LANGUAGETOOL_TIMEOUT_SECONDS=10
LANGUAGETOOL_MAX_TEXT_LENGTH=20000
SPELLING_GRAMMAR_QA_AUTO_SCHEDULE=false

# 认证
JWT_SECRET_KEY=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# 文件上传 / 存储
FILE_STORAGE_DIR=data/file_records
EXPORT_TASK_DIR=data/export_tasks
IMPORT_TASK_DIR=data/import_tasks
IMPORT_TASK_STAGING_TTL_SECONDS=86400
UPLOAD_MAX_SIZE_MB=100
UPLOAD_MAX_FILES_PER_BATCH=50
UPLOAD_MAX_FILES_PER_SELECTION=200
UPLOAD_MAX_TOTAL_SIZE_MB=2048
UPLOAD_MAX_REQUEST_SIZE_MB=2060
UPLOAD_MAX_EXPANDED_FILES=100
AI_MAX_FILE_SIZE_MB=2048
AI_INLINE_MAX_SIZE_MB=100
AI_MIN_FREE_DISK_MB=8192
AI_WORKER_JOB_TIMEOUT_SECONDS=1800
AI_WORKER_MEMORY_LIMIT_MB=4096
ARQ_AI_MAX_JOBS=1
DEFAULT_SIMILARITY_THRESHOLD=0.60

# 日志
LOG_LEVEL=INFO
```

生产环境额外关注：

- `APP_VERSION` 可在构建时写入前端 `app-version.txt`，供 `/api/app-version` 和前端更新提示使用。
- `DATABASE_APPLICATION_NAME` 用于在 `pg_stat_activity` 区分 app / worker。
- `SERVER_THREADPOOL_SIZE` 可按数据库连接池和 PgBouncer 池大小调节同步接口线程池。
- `APP_ENV_FILE`、`NGINX_HTTP_PORT`、`POSTGRES_DB`、`POSTGRES_USER`、`POSTGRES_PASSWORD` 等由 Docker Compose 读取；`APP_PUBLISH_PORT` 仅在 `USE_NGINX=0` 直连 app 时使用。

---

## 11. 典型业务流程

### 11.1 创建项目并上传源文档

```text
ProjectListView
  │ POST /api/projects
  ▼
api.py.create_project
  └─ 写入 projects（含 workflow_template_id）、默认工作流和资源设置

ProjectDetailView
  │ POST /api/projects/{project_id}/source-document
  ▼
api.py.upload_project_source_document
  ├─ 校验项目语言对、上传限制、绑定 TM/术语/词汇表
  ├─ task_file_service.build_task_workspace
  │   ├─ .doc: LibreOffice 转 .docx
  │   ├─ .docx: document_workspace.build_docx_workspace
  │   └─ 其它格式: adapters parse_with_options
  ├─ matcher.match_sentences_with_stats
  ├─ file_record_service.attach_source_document_to_file_record
  └─ 写入 file_records + segments，并保存源文件
```

### 11.2 工作台分页编辑与自动保存

```text
WorkbenchView / segment store
  │ GET /api/file-records/{id}
  │ GET /api/file-records/{id}/segments?skip=0&limit=100
  │ GET /api/file-records/{id}/preview?skip=0&limit=100
  │ GET /api/file-records/{id}/revisions
  │ GET /api/file-records/{id}/comments
  ▼
用户编辑句段
  ├─ 前端 dirtyEntries 暂存
  ├─ 防抖后 PUT /api/file-records/{id}/segments
  ├─ file_record_service.batch_update_segments
  └─ revision_service.create_revision 生成修改快照
```

外部译者的工作台句段读取与写入都由后端按 `workflow_step_id + display_index` 计算。读取时，后续流程阶段的译者可查看当前阶段及之前阶段的句段，以便获得完整审阅上下文；写入仍要求句段当前阶段与译者被指派阶段完全一致。若 `FileAssignment.segment_range_start/end` 为空，则范围覆盖整文件；若填写范围，则接口只下发落在该 1-based 闭区间内的句段。单句保存、批量保存、确认、替换、拆分、合并和项目同步都会复用同一套范围校验。

派稿到非首流程阶段时，后端会检查本次新增授权范围内是否仍有句段停留在紧邻的上一阶段。若有，首次保存返回结构化预检结果，前端要求操作者选择“指派并进入目标阶段”或“仅指派，暂不流转”。前者在同一数据库事务中完成授权写入、句段阶段推进和状态重置；后者只保存授权，译者可只读查看前序内容。系统不会自动跨越两个及以上流程阶段。

句段分页、增量 changes 和批量保存接口都会返回 `workflow_progress`。`segment.ts` 将其写回当前文件或合并视图文件，工作台底栏据活动句段的 `workflow_step_id` 显示当前阶段进度；项目页则按所有阶段汇总总流程进度。百分比最多保留两位小数，当前阶段同时显示 `completed_segments/total_segments`。

### 11.3 项目级预翻译

```text
ProjectDetailView / PreTranslateDialog
  │ POST /api/projects/{project_id}/pretranslation-runs
  ▼
pretranslation_runs + pretranslation_tasks
  ├─ 可选择 TM 重匹配、LLM 修正、术语/词汇表绑定
  ├─ local 后台任务或 Redis + ARQ worker
  ├─ 操作锁保护文件
  ├─ 通过 notifications / active task 查询进度
  └─ 任务完成后刷新项目进度和工作台句段
```

预翻译 LLM 阶段的稳定性约定：

- `PreTranslateDialog.vue` 提交 `llm_translation_unit` 时默认使用 `sentence`。句段模式不依赖模型返回段落级严格 JSON，能避免某一组 `sentence_id/source_hash` 校验失败导致整组句段全部失败。
- 后端仍支持 `paragraph`，但它属于上下文增强模式：会按段落/表格单元格组装上下文并要求模型返回严格 JSON，适合确认模型能稳定遵守 `translations`、`sentence_id`、`source_hash` 合同后再启用。
- Word 句段如带版式换行，LLM 阶段使用 `source_layout_text` 并把换行显式标记为 `⟦LB_n⟧`；结果写回前还原为 `\n`，校验失败会触发重试或记录错误。
- 后台 ARQ 队列按职责隔离：`arq:import` 处理上传和资源导入，`arq:auto-tm` 处理 auto-TM outbox 和自动重匹配，`arq:segment-sync` 处理项目重复句段同步，`arq:maintenance` 保留给手动 QA 和遗留维护任务，`arq:pretranslation` 处理预翻译 run，`arq:translation-review` 处理翻译内容校对任务。
- 预翻译队列分两层限流：`ARQ_PRETRANSLATION_MAX_JOBS` 控制同时执行多少个 run，`PRETRANSLATION_RUN_FILE_CONCURRENCY` 控制单个 run 内同时处理多少个文件；每个文件的 LLM 阶段还受 `LLM_MAX_CONCURRENCY` 限制。
- 预翻译任务即使整体状态为 `completed`，只要 `error_segments > 0`，前端也必须展示 `pretranslation_tasks.error`。不要只展示“成功/失败计数”，否则会掩盖真实原因，例如 JSON 校验失败、符号/数字保护失败或数据库写回失败。

### 11.4 TM 重匹配与保存到 TM

```text
工作台或预翻译
  │ POST /api/file-records/{id}/rematch
  ▼
matcher
  ├─ source_hash 精确匹配
  ├─ pg_trgm 模糊召回
  ├─ SequenceMatcher 重排
  ├─ pgvector 语义候选融合
  └─ 更新 segment.status / score / target_text / matched_* 元信息

工作台“保存到 TM”
  │ GET /api/file-records/{id}/save-to-tm/stats
  │ POST /api/file-records/{id}/save-to-tm
  ▼
translation_memory_service.batch_upsert_tm_entries
  ├─ 写入 memory_entries
  ├─ sync_tm_embeddings 回填向量
  └─ 可进入 auto_tm_rematch_queue 做后续自动重匹配
```

TM 范围支持 `selected` 与 `language_pair_all`。前者只检索文件显式绑定的库；后者仅按语言对过滤，不为“全选数百个库”构造庞大的 `collection_id IN (...)`，同时只保留一个主库用于确认后的 Auto-TM 写入。

### 11.5 AI 修正与规则注入

```text
WorkbenchView / PreTranslateDialog
  │ POST /api/file-records/{id}/llm-translate
  │ body: scope=fuzzy_only|none_only|all|all_with_exact, provider=auto|deepseek|openrouter
  ▼
api.py.llm_translate_file_record
  ├─ 合并任务语言对、项目 translation_guidelines、可复用 Markdown 规则、本次临时提示词
  ├─ 命中 glossary 后注入词汇表上下文
  ├─ llm_service.iter_batch_translate
  │   ├─ DeepSeek / OpenRouter fallback
  │   ├─ 并发、重试、stall timeout
  │   ├─ 保留数字、复选框、特殊符号、数学占位符和 Word 版式换行
  │   └─ SSE 返回 start / segment / error / complete
  └─ 写回译文并生成 revision
```

### 11.6 参考资料分析与应用

```text
ReferencePanel
  │ POST /api/reference/file-records/{id}/upload
  │ POST /api/reference/file-records/{id}/analyze
  ▼
reference_analyzer
  ├─ 解析 DOCX/PDF/XLSX/TXT 等参考文件
  ├─ 分类为术语、TM、风格参考或普通参考
  ├─ 对齐双语内容并生成 profile
  ├─ match 当前任务句段
  └─ apply 将高置信参考匹配写回工作台
```

### 11.7 QA、批注与修订确认

```text
WorkbenchView
  ├─ 术语 QA：生成 term_qa_reports / term_qa_report_items
  ├─ 拼写语法 QA：手动生成时调用 LanguageTool -> segment_qa_issues
  ├─ 翻译内容校对：见 11.8
  ├─ 问题标记：issue_markers
  ├─ 批注：segment_comments 支持选区和回复
  └─ 修订：segment_revisions 支持接受/拒绝/批量处理
```

### 11.8 翻译内容校对

```text
WorkbenchView / MergeView
  │ POST /api/file-records/{id}/translation-review-tasks
  │ 或 POST /api/merge-views/{view_id}/translation-review-tasks
  ▼
translation_review.service.run_review_with_rules（arq:translation-review）
  ├─ 读取 projects.translation_rules 规则文件
  ├─ 按批次（约 50 条）组装句段 + 规则喂给 LLM
  ├─ LLM 返回违规类别与问题列表
  ├─ 程序层锚点定位、去重、置信度归类
  ├─ 可选 Web 验证（web_verify）复核事实类问题
  ├─ 落库 translation_review_reports / _report_items / _agent_runs
  └─ 前端逐项 apply / restore / reject 或批量 apply / undo
```

校对结果可通过 `GET /api/translation-review-reports/{id}/export-docx` 和 `.../export-xlsx` 导出。应用建议会写回 `segments.target_text` 并生成 `segment_revisions`，便于追溯。

### 11.9 多语种 Excel 校对工作流

```text
ProjectDetailView（workflow_template_id === 'proofread'）
  │ ProofreadingPanel 上传 .xlsx
  │ POST /api/projects/{project_id}/proofreading/preview
  ▼
proofreading.preview_workbook
  ├─ 检测表头行、列角色与语言建议
  ├─ 标记不安全结构（公式/合并单元格/图表/数据验证/透视表）阻止插列
  └─ 返回 preview_token（暂存于 import_tasks）

用户映射原文列与各目标语言译文列
  │ POST /api/projects/{project_id}/proofreading-batches
  ▼
proofreading.create_batch_from_workbook
  ├─ 校验列映射、语言对一致、同表目标语言不重复
  ├─ 每个目标语言生成一个 FileRecord（xlsx_mode=proofread）并复用现有 Segment
  ├─ 写 proofreading_batches / proofreading_column_bindings / proofreading_segment_baselines（原译文基线）
  └─ 句段 source=imported_translation，status=none，等待校对

启动 LLM 校对
  │ POST /api/proofreading-batches/{batch_id}/generate
  ▼
proofreading.generate_batch（后台任务）
  ├─ 按目标语言分组，同 source_hash 的重复原文合并去重
  ├─ 注入 glossary 命中与 TM 参考（仅供参考，不覆盖）
  ├─ LLM 返回 reviewed_target_text + changed/reason/category/confidence
  ├─ 校验目标语言文字系统，写回 segment.target_text + segment_revisions
  ├─ 落 translation_review_reports（report_mode=proofread_generate）+ _report_items
  └─ 进度通过批次轮询；partial_failed 在 error_segments>0 时也要展示

导出合并 Excel
  │ POST /api/proofreading-batches/{batch_id}/exports
  │ GET  /api/proofreading-batches/{batch_id}/exports/latest
  ▼
proofreading.export_batch_xlsx
  ├─ 在每个译文列右侧插一列“（校对版）”
  ├─ 复制源列宽度、样式、数字格式、对齐和保护
  ├─ 写回校对后译文，扩展自动筛选范围
  └─ 落盘 data/proofreading_exports/{batch_id}.xlsx
```

### 11.10 译后文件导出

```text
WorkbenchView
  │ GET /api/file-records/{id}/export
  │ 或 POST /api/file-records/{id}/exports
  ▼
task_file_service.export_translated_task_file
  ├─ Word: document_exporter.export_translated_docx
  │   ├─ 译文中的 \n 写成 <w:br/> 或表格单元格内多个 <w:p>
  │   └─ 多行表格单元格优先复用原段落，必要时克隆最后一个段落样式
  ├─ PPTX/XLSX: 专用 exporter 原格式写回
  ├─ 其它格式: adapters.multi_format_exporter
  ├─ 双语 Word / 双语 TXT / TMX / XLIFF
  └─ 异步任务写入 data/export_tasks
```

### 11.11 英美式英语副本

```text
ProjectDetailView 选中一个中文→英语文件
  │ POST /api/projects/{project_id}/file-records/{file_record_id}/english-variant-copy
  ▼
english_variant_copy_service
  ├─ en-US 自动生成 en-GB；en-GB 自动生成 en-US
  ├─ 复制源文件、结构坐标和句段顺序，但不继承原语言资源绑定
  ├─ english_variant_converter 转换译文和 target_html，同时保留 HTML 结构
  ├─ 新句段 source=english_variant_conversion、status=none，等待人工复核
  └─ 返回处理句段数、变化句段数和替换次数
```

---

## 12. 启动与部署

### 12.1 后端开发模式

```powershell
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# 修改 .env 中 DATABASE_URL 与 JWT_SECRET_KEY
psql -U postgres -d tm_demo -f scripts/init_db.sql
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 19013 --reload
```

后端地址：`http://127.0.0.1:19013`  
API 文档：`http://127.0.0.1:19013/docs`

### 12.2 前端开发模式

```powershell
cd frontend
npm install
npm run dev
```

前端地址：`http://127.0.0.1:5173`

开发代理默认把 `/api` 转发到 `http://127.0.0.1:19013`。如果后端端口不同，可在 `frontend/.env.local` 中设置：

```env
VITE_API_PROXY_TARGET=http://127.0.0.1:19003
```

### 12.3 生产 Docker

```powershell
Copy-Item .env.prod.example .env.prod
# 修改 .env.prod：数据库、JWT、LLM、域名/端口等
docker compose -f docker-compose.prod.yml -f docker-compose.nginx.yml up -d --build
```

`docker-compose.prod.yml` 当前服务：

| 服务 | 说明 |
| --- | --- |
| `app` | FastAPI + 已构建 SPA，Gunicorn/UvicornWorker 在 Docker 内网监听 `19013` |
| `import-worker` / `worker` / `auto-tm-worker` / `segment-sync-worker` / `pretranslation-worker` / `translation-review-worker` | 分别处理上传与资源导入、普通维护、auto-TM、项目重复句段同步、预翻译队列、翻译内容校对队列 |
| `postgres` | `pgvector/pgvector:pg17`，初始化扩展和核心 schema |
| `db-migrate` | 启动时执行 `scripts/run_migrations.sh` 后退出 |
| `pgbouncer` | PostgreSQL 事务级连接池 |
| `redis` | 缓存和 ARQ 队列 |
| `languagetool` | 拼写/语法 QA 服务 |

Dockerfile 使用 Node 20 构建前端，再进入 Python 3.11 运行时；镜像内安装 LibreOffice、字体、p7zip、PostgreSQL client 等依赖。

---

## 13. 测试与维护

常用命令：

```powershell
# 后端测试
python -m pytest tests

# 前端类型检查与构建
cd frontend
npm run build

# 前端 E2E
cd frontend
npm run e2e
npm run e2e:concurrency

# 重建 TM 归一化字段
python scripts/rebuild_tm_fields.py --database-url "$env:DATABASE_URL" --batch-size 1000

# 回填 / 重建 pgvector embedding
python scripts/rebuild_tm_embeddings.py --database-url "$env:DATABASE_URL" --batch-size 500
python scripts/rebuild_tm_embeddings.py --database-url "$env:DATABASE_URL" --batch-size 500 --rebuild-all
```

当前测试覆盖重点：

- 认证、配置校验、角色/外部译者可见性、资源权限。
- DOCX 解析/导出：页眉页脚、脚注尾注、文本框、编号、分页、字段、OMML 数学公式、表格合并句段、软换行和表格单元格多段落换行还原。
- 多格式任务服务：CSV、Properties、HTML、ZIP、PPTX、XLSX 等解析和导出。
- TM 匹配、导入、向量生成、自动同步。
- 大规模 TM/TB：检索投影、持久化条目计数、文件句段统计与项目同步 outbox。
- 术语导入、词汇表导入、术语抽取、术语 QA。
- LLM：provider fallback、规则模板、临时提示词、符号/数学占位符/版式换行保护、语言对传递。
- 翻译内容校对：规则解析、批次 LLM 检查、锚点定位、应用/撤销、报告导出。
- 多语种 Excel 校对：工作簿预览、列映射、批次生成、合并 Excel 导出。
- 英美式英语转换：词典/规则转换、HTML 保真、双向副本、文件名去重和语言对限制。
- 项目状态、项目复制、任务删除级联、项目文件 ZIP 导出。
- 文件操作锁、导入任务存储、异步导出队列。
- 项目/文件指派：外部译者可见性、同文件多人分段可见/可写权限、空范围兼容和范围重叠校验。
- 文档统计、重复统计、匹配分析。
- 拼写/语法 QA、看板统计、用户活跃、LLM 模型趋势。

当前测试缺口：`quote_converter.py` 与 `/api/tools/quote-convert` 尚无专门的后端自动化测试，尤其需要补充 HTML 节点保留、编码回退、Office 格式保真和 50 MB 上传边界用例。

---

## 14. 关键约定

1. **接口命名**：新开发优先使用 `/api/projects`、`/api/file-records`、`/api/translation-memory`、`/api/term-bases`、`/api/glossary-bases`、`/api/reference`、`/api/.../proofreading*`、`/api/translation-review-*`；`/api/documents`、`/api/tm`、部分 `/api/termbase` 属于兼容路径。
2. **语言对**：项目、任务、TM、术语库、词汇表都要保持源语言/目标语言一致；后端通过 `language_pairs.py` 规范化别名。
3. **角色权限**：`super_admin` / `admin` 可管理用户；管理员和内部译者均可管理项目、指派、项目设置、资源库及统计等业务功能；外部译者默认只进入分配给自己的任务，并按文件指派的流程阶段与句段范围获得逐段可见/写权限。校对批次和翻译内容校对接口默认要求 `require_business_manager`（管理员或内部译者）。新增用户及修改用户表单信息仅限管理员。
4. **解析模式**：Word 支持 `full` 和 `body_only`，并带页眉页脚、脚注尾注、批注、超链接保留等解析选项。
5. **任务文件白名单**：前后端开放格式以 `frontend/src/constants/taskFiles.ts` 和 `task_file_service.get_supported_task_extensions()` 为准。
6. **大文档策略**：工作台句段、预览、修订、批注、搜索、替换都优先走服务端分页或后端全文处理，避免前端加载全文。
7. **句段状态与来源**：状态包括 `exact`、`fuzzy`、`none`、`confirmed`；`source` 记录 `tm`、`manual`、`llm`、`project_sync`、`english_variant_conversion`、`llm_review`、`imported_translation` 等来源。看板和状态统计将 `project_sync` 独立成桶，不再计作 TM 精确匹配。
8. **修订机制**：人工编辑、LLM 写回和校对应用都会创建 `segment_revisions`，前端可接受或拒绝。
9. **批注机制**：批注支持句段级和选区级锚点，回复通过 `parent_id` 形成线程。
10. **操作锁**：长耗时操作应先持有 file operation lock，完成或失败后释放。
11. **TM 匹配策略**：精确匹配只认 `source_hash`；模糊匹配混合 trigram、字符串相似度和可选 pgvector 得分。
12. **AI 输出保护**：LLM 结果会校验数字片段、复选框/特殊符号、数学公式占位符和版式换行，失败会通过 SSE `error` 返回。
13. **Word 换行保留**：`source_text` 只用于匹配和 hash，不承载版式换行；Word 解析保留 `source_layout_text`，译文换行统一保存为 `\n`，导出 DOCX 时再转换成 `<w:br/>` 或表格单元格 `<w:p>` 结构。
14. **预翻译 LLM 默认粒度**：批量预翻译默认传 `llm_translation_unit="sentence"`；`paragraph` 只作为可选上下文增强模式使用，避免模型未稳定遵守严格 JSON 合同时出现整组句段失败。
15. **预翻译错误可见性**：`pretranslation_tasks.error` 不只在任务 `failed` 时展示；当 `error_segments > 0` 时也要在前端状态中展示，便于直接定位模型输出校验、写回数据库或锁状态问题。
16. **翻译规则来源**：可复用规则使用 UTF-8 Markdown；用户在工作台或预翻译中手动输入的内容只作为本次临时提示词。翻译内容校对读取的是 `projects.translation_rules` 规则文件。
17. **资源类型区分**：TM 用于句段级记忆匹配；术语库用于译后术语一致性检查；词汇表用于 AI 预翻译上下文注入。
18. **TM 检索范围**：`selected` 只检索选中的库；`language_pair_all` 按语言对覆盖所有库并避免超长 ID 列表。无论哪种范围，都必须先校验任务与资源语言对一致。
19. **项目同步链路**。编辑框失焦会立即保存。确认译文进入 `project_segment_sync_outbox`，同一项目和语言对的相同原文共享一个任务。未确认的普通译文只有在项目允许时才随失焦传播。修订组单独按基线、权限和版本处理。详见下方的工作台同步说明。
20. **阶段进度口径**：项目页显示全流程汇总进度，工作台底栏显示活动句段所属阶段进度；接口写回后必须同步刷新 `workflow_progress`，不能只在首次加载文件时计算。
21. **导入导出队列**：大文件导入、资源导出、文件导出、翻译内容校对优先走任务状态接口；生产建议使用 Redis + ARQ worker。
22. **安全配置**：`.env` 不入库；`JWT_SECRET_KEY` 必须替换；LLM API Key、数据库密码等只放环境变量。
23. **中文编码**：代码和文档按 UTF-8 处理，中文注释、错误提示、前端文案和 Markdown 文档统一避免乱码。
24. **独立工具边界**：`/api/tools/quote-convert` 是无数据库写入的即时文件转换接口；其多格式处理不属于项目任务 adapters，`bs4` 也只服务于该工具的 HTML 分支。
25. **工作流模板**：`projects.workflow_template_id` 标识项目工作流类型，当前主要取值 `custom`（默认常规翻译流程）和 `proofread`（多语种 Excel 校对流程）。校对工作流在项目详情页用 `ProofreadingPanel` 替代常规上传入口，文件操作仍复用现有 FileRecord/Segment/工作台/修订链路。
26. **校对基线不可变**：`proofreading_segment_baselines.original_target_text` 在创建批次时固化，作为“校对前译文”对比基准；LLM 校对只改 `segments.target_text`，基线不随后续编辑变化，导出与统计据此判定 `changed_segments`。
27. **校对复用校对报告表**：多语种 Excel 校对与翻译内容校对共用 `translation_review_reports` / `_report_items`，通过 `report_mode` 与 `scope` 区分；不要为校对工作流另起一套报告表。

---

## 15. 演进方向

- 继续收敛旧接口别名，前端统一迁移到新路径。
- 明确 PDF / RAR 适配器的产品开放策略。
- 将 `init_db.sql` 与所有历史 `add_*.sql` 进一步收敛为清晰的幂等迁移链。
- 完善项目权限模型，尤其是外部译者可见范围和资源库访问边界。
- 扩展 TM 向量检索的 embedding 来源，当前为本地确定性向量。
- 增强多格式导出的视觉/结构一致性，尤其是复杂 DOCX、PPTX、XLSX、IDML、MIF、DXF。
- 为预翻译、翻译内容校对、多语种 Excel 校对、参考资料应用、合并视图、QA 和异步导出补充更多端到端测试。
- 为引号转换工具补充单元测试和接口测试，并评估是否将外部工具移植说明、格式处理器进一步拆分为更清晰的模块。
- 评估多语种 Excel 校对工作流对含公式/合并单元格工作簿的插列写回安全策略，必要时提供受控降级导出。

## 工作台同步与队列排查

### 保存和重复句传播

- 普通输入停顿 1.5 秒后保存。编辑框失焦、窗口失焦或页面隐藏时提前提交，组合输入等待输入法确认。切换工作台任务或离开路由前会等待保存，失败时保留当前页。浏览器强制终止进程无法保证网络提交完成。
- 编辑框失焦时，尚未提交的译文通过批量保存的 `sync_on_blur` 字段请求同步。服务端在同一事务写入版本和任务。已自动保存的句段使用带 `expected_version` 的独立接口。修订组使用单独的任务接口，按作者、原译文、源版本和目标权限重新校验。
- `PROJECT_SYNC_CONFIRMED_ONLY=true` 时，常规自动保存仅为已确认译文入队。`PROJECT_SYNC_BLUR_PROJECT_IDS` 控制失焦时传播未确认译文的项目范围，留空关闭，逗号分隔项目 UUID 可灰度启用，`*` 允许全部项目。关闭失焦传播不影响保存。同步跳过已关闭关联、受保护、已确认和有人工或导入译文的目标，以及待处理修订组。
- 单文件工作台用 SSE 通知拉取增量，重连后补拉一次。请求中的通知会合并成下一轮。合并视图每 4 秒检查当前页的句段 UUID 和版本，保存后短时补查。跨文件定位采用文件 ID 和句段编号，序号展示沿用合并页的全局顺序。
- TM 与术语查询会取消过时请求。交互查询单条 PostgreSQL 语句默认上限为 `WORKBENCH_MATCH_STATEMENT_TIMEOUT_MS=4000`，若 `TM_MATCH_STATEMENT_TIMEOUT_MS` 是更小的正数则采用该值。模糊查询超时后仍可用已取得的精确候选。此限制不改变批量预翻译和统计任务的超时设置。

### 部署和检查

先更新 API 和 `segment-sync-worker`、`auto-tm-worker`，再更新工作台前端。沿用现有表和索引，无新增迁移。使用 ARQ 时，两个 worker 分别每 5 秒和 30 秒补查队列。检查 `project sync outbox processed` 日志中的 `queue_ms` 和 `duration_ms`，可区分等待认领与执行耗时。热点句段的锁等待上限为 750 毫秒，失败会回滚整组，最多尝试 5 次。自动 TM 重匹配按块提交，处理期间新增的工作保留在队列。

在目标数据库可用下列只读查询检查积压和阻塞。只在出现积压时结合 worker 日志排查，不要直接清空队列。

```sql
SELECT status, count(*) AS jobs, min(last_enqueued_at) AS oldest_enqueue
FROM project_segment_sync_outbox
WHERE status IN ('pending', 'processing', 'failed')
GROUP BY status;

SELECT status, count(*) AS files, min(first_pending_at) AS oldest_pending
FROM auto_tm_rematch_queue
WHERE pending_entry_count > 0 OR status = 'running'
GROUP BY status;

SELECT pid, application_name, now() - xact_start AS transaction_age,
       wait_event, pg_blocking_pids(pid) AS blockers
FROM pg_stat_activity
WHERE datname = current_database() AND wait_event_type = 'Lock';
```

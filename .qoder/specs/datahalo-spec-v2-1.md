# DataHalo V2.1 Implementation Plan

## Context

DataHalo 是专为金融数据场景设计的 Markdown 文件智能管理平台。需要从零构建完整系统，支持三类预置金融数据分类（含双时段榜单）、管理员自定义分类、64位高强度 API Key 认证、文件上传/下载（API + Web 双模）、管理后台。目标部署在 Ubuntu 22.04 LTS 裸机环境。

## Tech Stack

| 层级 | 选型 | 说明 |
|------|------|------|
| 后端 | Python + FastAPI | 同步模式（SQLite 并发有限） |
| 前端 | Jinja2 SSR + Pico CSS | 无需独立前端项目 |
| 数据库 | SQLite + SQLAlchemy ORM | WAL 模式提升并发读性能 |
| 部署 | systemd + Nginx + UFW | 裸机部署，无 Docker |

## Project Structure

```
DataHaloSys/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI 入口：路由挂载、中间件、启动事件
│   ├── config.py                # Pydantic BaseSettings 配置
│   ├── database.py              # SQLAlchemy Engine/Session/Base
│   ├── dependencies.py          # 公共依赖注入（get_db, verify_api_key, verify_admin）
│   ├── security.py              # bcrypt 工具、API Key 字符集、CSRF
│   ├── exceptions.py            # 自定义异常 + 全局处理器
│   ├── models/
│   │   ├── __init__.py
│   │   ├── category.py          # Category 表
│   │   ├── api_key.py           # ApiKey 表
│   │   ├── file_record.py       # FileRecord 表
│   │   └── admin.py             # AdminUser + AdminSession 表
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── category.py
│   │   ├── api_key.py
│   │   └── file_record.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── category_service.py  # 分类 CRUD + 模板→正则转换
│   │   ├── api_key_service.py   # Key 生成/验证/管理
│   │   ├── file_service.py      # 上传/校验/存储/下载/ZIP打包
│   │   └── admin_service.py     # 管理员认证/Session/统计
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── api_upload.py        # POST /api/v1/upload
│   │   ├── api_files.py         # GET  /api/v1/files, 单文件下载
│   │   ├── web_upload.py        # 网页上传
│   │   ├── web_download.py      # 网页下载 + 批量ZIP
│   │   └── web_admin.py         # 管理后台全部页面
│   ├── templates/
│   │   ├── base.html
│   │   ├── upload.html
│   │   ├── download.html
│   │   ├── admin/
│   │   │   ├── login.html
│   │   │   ├── dashboard.html
│   │   │   ├── categories.html
│   │   │   ├── category_form.html
│   │   │   └── api_keys.html
│   │   └── partials/
│   │       ├── file_table.html
│   │       ├── flash.html
│   │       └── pagination.html
│   └── static/
│       ├── css/style.css
│       └── js/app.js
├── scripts/
│   ├── init_db.py               # 初始化数据库 + 插入预设分类
│   ├── create_admin.py          # CLI 创建管理员
│   └── deploy/
│       ├── datahalo.service     # systemd 单元
│       ├── nginx.conf           # Nginx 反向代理
│       └── setup.sh             # 一键部署脚本
├── tests/
│   ├── conftest.py
│   ├── test_category_service.py
│   ├── test_api_key_service.py
│   ├── test_file_service.py
│   └── test_api_endpoints.py
├── requirements.txt
└── .env.example
```

生产环境文件存储路径：
```
/data/datahalo/
├── db/datahalo.db
├── uploads/{category_identifier}/   # 按分类标识分目录
└── temp/                            # ZIP临时目录（定时清理）
```

## Database Schema

### categories 表

| 列 | 类型 | 约束 | 说明 |
|----|------|------|------|
| id | INTEGER | PK AUTO | - |
| name | VARCHAR(64) | NOT NULL | 显示名称 |
| identifier | VARCHAR(20) | UNIQUE NOT NULL | 标识符 |
| naming_template | VARCHAR(128) | NOT NULL | 命名模板 |
| filename_regex | VARCHAR(256) | NOT NULL | 校验正则 |
| description | TEXT | NULLABLE | 描述 |
| is_preset | BOOLEAN | DEFAULT FALSE | 是否预设 |
| is_enabled | BOOLEAN | DEFAULT TRUE | 是否启用 |
| has_period | BOOLEAN | DEFAULT FALSE | 含时段字段（仅phb300） |
| period_values | VARCHAR(128) | NULLABLE | 时段值JSON `["mor","aft"]` |
| created_at | DATETIME | DEFAULT NOW | - |
| updated_at | DATETIME | DEFAULT NOW | - |

预设数据：

| identifier | name | filename_regex | has_period |
|---|---|---|---|
| hy | 行业资金流 | `^\d{8}_HY\.md$` | FALSE |
| phb300 | 排行榜前300 | `^\d{8}_list_(mor\|aft)\.md$` | TRUE |
| kx | 24小时快讯 | `^\d{8}\.md$` | FALSE |

### api_keys 表

| 列 | 类型 | 约束 | 说明 |
|----|------|------|------|
| id | INTEGER | PK AUTO | - |
| key_prefix | VARCHAR(20) | NOT NULL | `sk_upload_` + 前8位明文（辨识+快速筛选） |
| key_hash | VARCHAR(128) | NOT NULL | bcrypt哈希(cost=12) |
| label | VARCHAR(64) | NULLABLE | 管理员备注 |
| is_active | BOOLEAN | DEFAULT TRUE | - |
| created_at | DATETIME | DEFAULT NOW | - |
| last_used_at | DATETIME | NULLABLE | - |

### file_records 表

| 列 | 类型 | 约束 | 说明 |
|----|------|------|------|
| id | INTEGER | PK AUTO | - |
| filename | VARCHAR(128) | NOT NULL | 原始文件名（不修改） |
| category_id | INTEGER | FK→categories.id | - |
| file_date | DATE | NOT NULL | 从文件名解析 |
| period | VARCHAR(16) | NULLABLE | 仅phb300: mor/aft |
| file_size | INTEGER | NOT NULL | bytes |
| storage_path | VARCHAR(512) | NOT NULL | 磁盘相对路径 |
| md5_hash | VARCHAR(32) | NOT NULL | 校验和 |
| uploaded_by_key_id | INTEGER | FK→api_keys.id | 上传Key |
| uploaded_at | DATETIME | DEFAULT NOW | - |

唯一约束: `UNIQUE(category_id, filename)` — 同分类下文件名唯一

### admin_users 表

| 列 | 类型 | 说明 |
|----|------|------|
| id | INTEGER PK | - |
| username | VARCHAR(32) UNIQUE | 管理员用户名 |
| password_hash | VARCHAR(128) | bcrypt哈希 |
| created_at | DATETIME | - |

### admin_sessions 表

| 列 | 类型 | 说明 |
|----|------|------|
| id | INTEGER PK | - |
| session_token | VARCHAR(64) UNIQUE | 随机token |
| admin_id | INTEGER FK | 关联管理员 |
| expires_at | DATETIME | 过期时间（24h） |
| created_at | DATETIME | - |

## API Endpoints

### 公开 API（需 API Key）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/upload` | 文件上传（X-API-Key 认证） |
| GET | `/api/v1/files` | 文件列表（参数: category, period, date_from, date_to, page, page_size） |
| GET | `/api/v1/files/{file_id}/download` | 单文件下载 |

### 网页路由

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 重定向到 `/web/download` |
| GET/POST | `/web/upload` | 上传页面 + 处理表单 |
| GET | `/web/download` | 下载页面（含分类/时段筛选） |
| POST | `/web/download/batch` | 批量ZIP下载 |
| GET | `/web/download/{file_id}` | 单文件下载 |

### 管理后台路由

| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST | `/admin/login` | 登录 |
| POST | `/admin/logout` | 登出 |
| GET | `/admin/dashboard` | 统计面板 |
| GET/POST | `/admin/categories` | 分类列表 / 创建 |
| GET | `/admin/categories/new` | 新建表单 |
| GET/POST | `/admin/categories/{id}/edit` | 编辑 |
| POST | `/admin/categories/{id}/toggle` | 启用/禁用 |
| POST | `/admin/categories/{id}/delete` | 删除 |
| GET/POST | `/admin/api-keys` | Key列表 / 生成 |
| POST | `/admin/api-keys/{id}/disable` | 禁用Key |

## Key Algorithms

### API Key 生成
- 字符集: `A-Za-z0-9!@#%^&*()` 排除 `l,I,1,O,0` → 67个字符
- 长度: 64字符 → 熵 ≈ 388 bits (> 380)
- 格式: `sk_upload_` + 64字符随机串
- 存储: key_prefix(前19字符) + bcrypt哈希(cost=12)
- 验证: 前缀匹配 → bcrypt.checkpw 逐条比对

### 命名模板→正则转换
1. 校验模板：包含且仅包含一个`{date}`，以`.md`结尾，无路径字符和通配符
2. 按`{date}`分割为前缀/后缀
3. 对前缀/后缀用`re.escape()`转义正则元字符
4. 拼接: `^\d{8}` + escaped_suffix + `$`

### 文件名校验
1. `re.fullmatch(category.filename_regex, filename)` 严格匹配
2. 提取前8位为日期，`datetime.strptime` 验证合法性
3. phb300: 捕获组提取 period (mor/aft)

## Security Measures

- **文件名**: 正则严格匹配，杜绝路径穿越
- **存储路径**: `os.path.realpath()` 验证在 UPLOAD_DIR 之下
- **API Key**: bcrypt 哈希存储，永不存明文
- **Admin Session**: HttpOnly + Secure + SameSite=Strict Cookie
- **CSRF**: 所有POST表单含 CSRF token
- **速率限制**: slowapi — 上传60次/分, 登录5次/分
- **SQL注入**: SQLAlchemy ORM 参数化查询
- **XSS**: Jinja2 默认 HTML 转义
- **安全头**: X-Content-Type-Options, X-Frame-Options

## Implementation Steps

### Phase 1: 项目骨架与数据库
1. 初始化项目目录结构和所有 `__init__.py`
2. 编写 `requirements.txt`
3. 实现 `app/config.py` — Pydantic BaseSettings
4. 实现 `app/database.py` — Engine/Session/Base (SQLite WAL模式)
5. 实现所有 ORM 模型 (`models/`)
6. 编写 `scripts/init_db.py` — 建表 + 插入3个预设分类
7. 实现基础 `app/main.py` — 能启动、能建表

### Phase 2: 核心服务层
8. 实现 `app/security.py` — API Key 字符集定义、bcrypt 工具函数
9. 实现 `app/services/category_service.py` — CRUD + template_to_regex + validate_template
10. 实现 `app/services/api_key_service.py` — 生成/验证/管理
11. 实现 `app/services/file_service.py` — 上传校验/存储/查询/下载/ZIP打包
12. 实现 `app/exceptions.py` — 自定义异常类

### Phase 3: API 端点
13. 实现 `app/dependencies.py` — DB注入/API Key校验依赖
14. 实现 `app/schemas/` — 所有Pydantic请求/响应模型
15. 实现 `app/routers/api_upload.py` — POST /api/v1/upload
16. 实现 `app/routers/api_files.py` — GET /api/v1/files + 下载
17. 编写 API 端点测试

### Phase 4: 管理后台
18. 实现 `app/services/admin_service.py` — 认证/Session/统计
19. 编写 `scripts/create_admin.py` — CLI 创建管理员
20. 实现 `app/templates/base.html` — 基础布局(引入 Pico CSS)
21. 实现管理员登录页面和认证流程
22. 实现分类管理页面（CRUD + 启用/禁用 + 规则保护）
23. 实现 API Key 管理页面（生成 + 一次性明文显示 + 禁用）
24. 实现统计面板（分类文件数/最后上传时间/phb300时段分布）

### Phase 5: 网页上传与下载
25. 实现上传页面 — 分类下拉/规则提示/实时校验/Key输入
26. 实现下载页面 — 分类筛选/phb300时段二次筛选/文件列表
27. 实现批量ZIP下载功能（选中/全部/最新）
28. 实现 `app/static/js/app.js` — 前端交互逻辑
29. 实现 `app/static/css/style.css` — 自定义样式

### Phase 6: 安全加固
30. 添加速率限制 (slowapi)
31. 添加 CSRF 保护
32. 添加安全响应头中间件
33. 文件存储路径安全验证
34. 全局异常处理完善（API→JSON, Web→错误页面）

### Phase 7: 部署配置
35. 编写 `scripts/deploy/datahalo.service` — systemd 单元
36. 编写 `scripts/deploy/nginx.conf` — Nginx 反向代理 + SSL
37. 编写 `scripts/deploy/setup.sh` — 一键部署脚本 + UFW
38. 编写 `.env.example`

### Phase 8: 测试验证
39. 编写完整测试用例（分类校验/Key生成验证/上传流程/下载流程）
40. 端到端测试全部验收标准场景
41. 临时文件定时清理（crontab 清理 /data/datahalo/temp/）

## Critical Files

- `app/services/file_service.py` — 文件操作核心（上传/校验/存储/下载/打包）
- `app/services/category_service.py` — 分类管理 + 命名规则引擎
- `app/services/api_key_service.py` — 高强度Key生成与bcrypt验证
- `app/models/category.py` + `app/models/file_record.py` — 数据模型基础
- `app/routers/api_upload.py` — 上传核心流程串联

## Verification Plan

1. **单元测试**: `pytest tests/` — 覆盖核心算法（正则转换、Key生成验证、文件名校验）
2. **API 测试**: 使用 httpx TestClient 测试所有 API 端点
3. **验收场景测试**:
   - `20260312_list_mor.md` + category=phb300 → 成功
   - `20260312_list_aft.md` + category=phb300 → 成功
   - `20260312_list_noon.md` + category=phb300 → 400
   - `20260312_HY.md` + category=hy → 成功
   - `20260312_hy.md`（小写） + category=hy → 400
   - `20260312.md` + category=kx → 成功
   - 自定义分类模板含 `*` → 拦截
   - 无效 category → 400
4. **本地运行**: `uvicorn app.main:app --reload` 验证完整Web界面流程
5. **部署脚本**: 在 Ubuntu 22.04 环境中执行 setup.sh 验证

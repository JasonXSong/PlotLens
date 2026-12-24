# Plot Lens — AI 小说阅读器

导入小说 → 按章节存储 → AI 助手完成「剧情概括 / 人物分析 / IF 分支续写」。
前后端分离：后端 Python（Poetry + FastAPI + Google ADK），前端 Vue 3 + TypeScript。

## 目录结构

```
plot_lens/
├── backend/          # FastAPI + SQLModel(SQLite) + google-adk + litellm
│   └── app/
│       ├── main.py           # 入口
│       ├── config.py         # 配置
│       ├── db/               # engine / session / init
│       ├── models/           # SQLModel 表定义
│       ├── schemas/          # Pydantic 请求/响应
│       ├── api/              # 路由层
│       ├── services/parser/  # TXT/EPUB 解析 + 章节切分
│       ├── agents/           # 模型封装 + 概括 Agent
│       └── tasks/            # 后台任务（导入）
├── frontend/         # Vue 3 + TS + Element Plus + Pinia
└── PRD.md / 技术方案设计.md
```

## 快速开始

### 1. 后端

```bash
cd backend
# 国内网络建议走镜像（已写入 pyproject.toml）
POETRY_VIRTUALENVS_IN_PROJECT=true poetry install
poetry run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- `POETRY_VIRTUALENVS_IN_PROJECT=true`：venv 建在 `backend/.venv`（可省略，默认建在 poetry 缓存目录）。
- 首次启动自动建表，SQLite 落在 `backend/data/plot_lens.db`。

### 2. 前端

```bash
cd frontend
npm install
npm run dev   # http://localhost:5173，/api 代理到 127.0.0.1:8000
```

### 3. 配置模型

打开前端「设置」页，选择调用方式：

- **DeepSeek API**：填 API Key + Base URL（默认 `https://api.deepseek.com`）+ 模型名 `deepseek-flash`
- **Ollama**：填服务地址（如 `http://192.168.x.x:11434`）+ 模型名（如 `qwen2.5:7b`）

官方现行模型为 `deepseek-flash`（V4.1-Flash）和 `deepseek-v4-pro`；`deepseek-chat` 为旧别名，建议使用 `deepseek-flash`。

## 常见问题

**litellm 报 `Invalid port: ':1]'`**：本机代理环境变量 `NO_PROXY` 含 IPv6 的 `[::1]` 导致 litellm 解析失败。DeepSeek / Ollama 均为直连，启动后端前清理代理变量即可：

```bash
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
# 或修正 NO_PROXY，去掉 ::1 / [::1]
```

## 当前进度

- [x] 后端骨架：数据模型、导入解析（TXT/EPUB）、书库/章节 API、概括 SSE 链路、模型配置 API
- [x] 前端骨架：Vue3+TS 脚手架、路由、Pinia、书库/阅读/AI/设置四页
- [x] P0：结构化摘要 JSON + 章节摘要缓存 + 区间增量复用
- [x] P1：人物抽取（自动/手动）+ 四维性格档案 + 转变/丰满判定
- [x] P2：IF 分支续写（章节/剧情锚点）+ 分段续写 + 分支树接口
- [x] 分支树 UI：递归展示子分支、查看续写正文、继续续写（弹窗）
- [x] 章节手动修正：识别失败自动标 `needs_fix`；阅读页可编辑标题/正文并标记已修正
- [x] 书库元数据编辑（书名/作者/简介/封面 URL）与删除书籍（级联清理章节/摘要/人物/分支/用量）
- [x] 阅读器设置：字号 / 字体（默认·宋体·楷体）/ 主题（浅色·护眼·暗色，localStorage 记忆）
- [x] 阅读进度记忆：按书记住上次章节 + 滚动位置（localStorage）
- [x] 区间摘要缓存命中：同 book/区间/模型 再次请求直接返回
- [x] 人物逐章性格档案：逐章分析（只看提及该人物的章节）→ `CharacterProfile` 按章落库 → 汇总为 `CharacterAnalysis`（含 `chapter_profiles`）
- [x] 续写约束强度接入 prompt：仅参考 / 严格遵循（前端可选）
- [x] 人物分析历史：`GET /api/characters/{id}/analyses` + AI 面板「历史分析」列表可点击查看
- [x] 人物编辑 UI：姓名 / 别名 / 描述（PUT `/api/characters/{id}`）
- [x] 续写「前情章数」可调（context_chapters，旧版写死 20）
- [x] 续写上下文融入人物性格档案（性格标签 / 信念 / 行为模式 / 目标 / 分析结论，取最新分析）
- [x] `GET /api/books/{id}/summaries` 已缓存摘要列表 + 前端「已缓存摘要」弹窗查看
- [x] token 用量统计：每次 AI 结果显示「本次用量」；设置页显示「累计 Token 用量」（`/api/usage/summary`）
- [x] 失败自动重试：非流式重试 3 次（1s/3s 退避，401 等不重试）；流式首包前失败可重试
- [x] DeepSeek 调用默认关闭思考模式（`extra_body={"thinking":{"type":"disabled"}}`）：省 token、避免 JSON 被截断

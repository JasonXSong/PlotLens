# AI 小说阅读器（Plot Lens）产品需求文档（PRD）

| 项 | 内容 |
|---|---|
| 文档版本 | v1.0 |
| 状态 | 已确认（需求闭环） |
| 日期 | 2026-12-23 |
| 范围 | P0 + P1 + P2（第一版全部交付） |

---

## 1. 项目概述

### 1.1 背景与目标

构建一个本地运行的 AI 小说阅读器：导入小说 → 按章节存储 → 用 AI 助手完成「剧情概括」「人物性格分析」「IF 分支续写」三大能力。模型调用方式可在前端切换（DeepSeek API / Ollama 本地模型）。

### 1.2 范围

**In Scope（第一版 = P0+P1+P2）**

| 模块 | 内容 |
|---|---|
| 导入与解析 | TXT + EPUB，中文编码自动检测，流式解析 10MB+ 文件 |
| 书库 | 多本书 + 元数据（书名/作者/封面/简介） |
| 章节 | 按「第 X 章」识别，识别失败提示用户手动修正 |
| 剧情概括 | 单章 / 第 N~M 章，结构化输出，支持增量复用 |
| 人物分析 | 自动抽取 + 手动指定，指定章节范围分析，跨章比对判定「转变 / 丰满」 |
| IF 分支续写 | 锚点（章节号 + 剧情描述检索），一条锚点多条分支，分支可继续向下（剧情树），模仿原著文风 |
| 模型接入 | 全局配置，DeepSeek（Key + 自定义 base_url）与 Ollama（局域网远程），前端可选 |

**Out of Scope（P3，本版不做）**
- RAG 向量检索（用分层摘要缓存替代）
- 多用户与鉴权（单用户本地运行）
- 任务队列升级（Celery/ARQ；用 FastAPI 后台任务 + 进度查询）
- 精细文风模仿/微调（基础版「模仿文风」在 P2 内）

### 1.3 术语

| 术语 | 含义 |
|---|---|
| 章节摘要 | 单章的结构化剧情摘要，缓存复用 |
| 区间摘要 | 第 N~M 章的聚合概括，由章节摘要 map-reduce 而来 |
| 人物档案 | 跨章节累积的人物信息（别名、性格维度、证据、首登场） |
| 转变（transformation） | 跨章节比对后，人物性格维度发生冲突/改变，输出转变 + 原因 |
| 丰满（enrichment） | 跨章节比对后，性格维度不冲突，只是补充/细化 |
| 分支（Branch） | 在某个锚点之后、按用户剧情展开的一条续写剧情 |
| 剧情树 | 分支可继续分支形成的树形结构 |
| 锚点 | 续写的起点：章节号 或 剧情描述（从摘要检索定位） |

---

## 2. 总体架构概览

前后端分离：

```
┌─────────────────────────────┐
│  前端 Vue 3 + Element Plus   │  ← 书库/目录/阅读/AI面板/设置
│  (Vite + Pinia + Router)     │
└──────────────┬──────────────┘
               │ REST + SSE（流式）
┌──────────────▼──────────────┐
│  后端 FastAPI (Python/Poetry)│
│  ├ 解析服务（编码/章节切分）   │
│  ├ 存储层 SQLite              │
│  ├ Agent 编排层（Google ADK） │
│  │   ├ 概括 Agent             │
│  │   ├ 人物分析 Agent          │
│  │   └ 续写 Agent             │
│  ├ 后台任务 + 进度查询         │
│  └ 模型适配层（LiteLLM）      │
└──────┬───────────────┬───────┘
       │               │
  DeepSeek API    Ollama（局域网）
```

**关键点**：ADK 的模型层基于 LiteLLM，DeepSeek 与 Ollama 均通过 LiteLLM 接入；三个功能各对应一个独立 Agent。

---

## 3. 功能需求

### 3.1 小说导入与解析

| 项 | 规格 |
|---|---|
| 支持格式 | TXT、EPUB |
| 编码 | 自动检测 GBK / GB2312 / UTF-8 |
| 文件规模 | 10MB+ 流式解析 |
| 章节识别 | 正则匹配「第 X 章」（中文数字/阿拉伯数字） |
| 失败兜底 | 识别失败的章节标记为「待修正」，提示用户手动修正标题/边界 |
| 元数据 | 书名、作者、封面、简介（可导入后编辑） |

**流程**：上传 → 创建导入任务（后台）→ 解析/切分 → 入库 → 前端展示章节列表，未识别项高亮提示。

### 3.2 书库与章节管理

- 书库：列表、详情、编辑元数据、删除。
- 章节：目录树、读取正文、手动修正标题/分章边界。
- 阅读：正文展示（支持基础阅读体验，见 3.7）。

### 3.3 剧情概括

**输入**
- 单章：`book_id + chapter_id`
- 区间：`book_id + start_chapter_id + end_chapter_id`

**输出（结构化 JSON）**

```json
{
  "chapter_no": 1,
  "title": "章节标题",
  "summary": "本章发生了什么",
  "key_turning_points": ["关键转折1", "关键转折2"],
  "foreshadowing": ["伏笔/线索"],
  "characters_involved": ["人物A", "人物B"],
  "next_hint": "章末悬念 / 引出下章"
}
```

**规则**
- 章节摘要缓存复用：同一章 + 同一模型不重复生成。
- 增量复用：已概括 1~10 章，再概括 1~20 章时，复用前 10 章摘要，只补算 11~20，再做区间聚合（map-reduce）。
- 区间摘要由「章节摘要」聚合生成，不直接读全文。

### 3.4 人物分析

**输入**
- 人物确定方式：模型自动抽取 或 用户手动指定（两者皆可）。
- 分析范围：用户指定的章节区间。

**流程（三步）**
1. **抽取**：从文本自动识别人物（含别名归一），用户可手动增删/合并。
2. **分章分析**：对指定章节范围，按章生成结构化性格档案。
3. **跨章比对**：对相邻/选定区间两两比对，输出判定。

**结构化性格档案 schema**

```json
{
  "character": "人物名",
  "chapter_range": {"start": 1, "end": 20},
  "profile": {
    "personality_traits": ["标签1", "标签2"],
    "beliefs": ["信念"],
    "behavior_patterns": ["行为模式"],
    "goals": ["目标"]
  },
  "evidence": [
    {"chapter": 3, "quote": "原文引用", "trait": "标签1"}
  ]
}
```

**判定输出**

```json
{
  "character": "人物名",
  "verdict": "transformation | enrichment",
  "changes": [
    {
      "dimension": "性格标签",
      "before": "冷漠",
      "after": "重情",
      "reason": "转变原因",
      "trigger_chapters": [12, 15]
    }
  ],
  "summary": "整体结论"
}
```

**判定规则**：基于结构化字段直接比较（性格标签 + 信念 + 行为模式）；维度冲突 → 转变 + 原因；不冲突 → 丰满（补充/细化）。

### 3.5 IF 分支续写

**输入**
- 锚点：`章节号` 或 `剧情描述`（从摘要检索匹配定位章节）。
- 用户想要的剧情（自然语言描述）。
- 约束强度：**仅参考**（默认，保留原著逻辑优先，可放宽）。

**上下文组装（默认，N 可调，N=20）**

```
最近 5 章原文 + 前 20 章章节摘要 + 相关人物档案
```

**输出**
- 续写正文（Markdown，模仿原著文风）。
- 目标字数：默认 **10000 字/次，可配置**。
- 说明：10000 字超单次模型输出上限，实现时按「分段生成 + 衔接拼接」策略产出，以模型实际输出能力滚动续写至目标字数或用户停止。

**分支管理**
- 一个锚点可创建多条分支。
- 分支可继续向下分支（形成剧情树）。
- 每条分支记录：锚点、父分支（可空）、用户剧情前提、续写内容、模型、参数。

### 3.6 模型接入与配置

| 项 | 规格 |
|---|---|
| 配置粒度 | 全局配置（一次设置，所有 Agent 调用生效） |
| DeepSeek | `api_key` + `base_url`（可自定义，默认官方）+ `model`（deepseek-chat / deepseek-reasoner） |
| Ollama | `base_url`（局域网，如 `http://192.168.x.x:11434`）+ `model`（如 `qwen2.5:7b` 等小模型） |
| 选择方式 | 前端设置页切换 provider；所有 Agent 按当前激活 provider 调用 |
| Key 存储 | 后端配置，不暴露给前端 |
| 稳定性 | token 计数展示 + 失败自动重试（指数退避） |
| 结构化 | JSON mode / function calling 保证人物分析、摘要可解析 |

### 3.7 阅读器（基础）

- 字体/字号/主题/暗色模式/进度记忆（基础实现）。

---

## 4. 非功能需求

| 项 | 要求 |
|---|---|
| 运行形态 | 本地单机，无鉴权 |
| 流式 | AI 输出 SSE 流式（打字机效果） |
| 长任务 | 后台任务 + 进度查询（不阻塞请求） |
| 成本控制 | token 计数展示 |
| 容错 | LLM 调用失败自动重试；结构化输出解析失败可重试/降级 |

---

## 5. 核心数据结构（概念模型）

```
Book（书）
  ├─ Chapter（章）
  │    └─ ChapterSummary（章摘要，缓存）
  ├─ RangeSummary（区间摘要，缓存）
  ├─ Character（人物）
  │    ├─ CharacterProfile（分章性格档案）
  │    └─ CharacterAnalysis（转变/丰满判定）
  └─ Branch（分支，树结构）
       └─ BranchContent（续写内容）

ModelConfig（全局模型配置）
Task（后台任务，进度/状态）
```

关键字段要点：
- **Chapter**：`book_id`、`index`（排序）、`title`、`content`、`word_count`、`needs_fix`（待修正标记）。
- **ChapterSummary / RangeSummary**：`model`、`content(JSON)`、`created_at`，作为缓存键的一部分。
- **Character**：`book_id`、`name`、`aliases`、`first_appearance`。
- **CharacterProfile**：`character_id`、`chapter_id`、`traits(JSON)`、`evidence(JSON)`。
- **CharacterAnalysis**：`character_id`、`range_a/range_b`、`verdict`、`changes(JSON)`。
- **Branch**：`book_id`、`anchor_type(chapter|plot)`、`anchor_chapter_id`、`anchor_plot_desc`、`parent_branch_id`、`premise`。
- **BranchContent**：`branch_id`、`content`、`word_count`、`model`、`settings(JSON)`。

---

## 6. API 边界（REST + SSE）

| Method | Path | 说明 |
|---|---|---|
| POST | `/api/books/import` | 上传文件，创建导入任务 |
| GET | `/api/tasks/{id}` | 查询任务进度 |
| GET/POST | `/api/books` | 书库列表 / 新建 |
| GET/PUT/DELETE | `/api/books/{id}` | 详情 / 编辑 / 删除 |
| GET | `/api/books/{id}/chapters` | 章节目录 |
| GET/PUT | `/api/chapters/{id}` | 正文 / 手动修正 |
| POST | `/api/books/{id}/summaries` | 生成单章/区间摘要（SSE 流式） |
| GET | `/api/books/{id}/summaries` | 查询已缓存摘要 |
| POST | `/api/books/{id}/characters/extract` | 自动抽取人物 |
| POST | `/api/books/{id}/characters/analyze` | 指定人物+范围分析（SSE） |
| GET | `/api/books/{id}/characters` | 人物列表 + 档案 |
| POST | `/api/books/{id}/branches` | 创建分支 + 续写（SSE） |
| GET | `/api/books/{id}/branches` | 分支树 |
| POST | `/api/branches/{id}/continue` | 分支下继续分支续写 |
| GET/PUT | `/api/models/config` | 模型配置 |
| POST | `/api/models/test` | 测试模型连通性 |

> 流式接口走 SSE；长任务（批量概括、全本人物抽取）走 `Task` 进度模型。

---

## 7. Agent 编排与上下文策略

### 7.1 三个 Agent（Google ADK）

| Agent | 职责 | 可用工具 | 输出 |
|---|---|---|---|
| 概括 Agent | 单章/区间概括 | 读章节、读已有摘要缓存 | 结构化摘要 JSON |
| 人物分析 Agent | 抽取 + 分章分析 + 跨章比对 | 读章节、读摘要、读写人物档案 | 性格档案 + 转变/丰满判定 JSON |
| 续写 Agent | IF 分支续写 | 读摘要缓存、读人物档案、读原文、锚点检索 | 续写正文（分段拼接） |

### 7.2 上下文策略（分层摘要，替代 RAG）

1. **章节级**：每章一份结构化摘要（缓存）。
2. **区间级**：区间概括由章节摘要 map-reduce 聚合。
3. **人物级**：人物档案跨章节增量累积。
4. **续写**：`最近 5 章原文 + 前 20 章摘要 + 相关人物档案`（N 可配，默认 20）。

---

## 8. 里程碑（第一版 = P0+P1+P2）

| 阶段 | 内容 | 交付 |
|---|---|---|
| **P0** | 项目骨架、导入解析、书库章节、单章/区间概括、模型切换 | 可导入 + 可概括 |
| **P1** | 人物抽取 + 分章分析 + 转变/丰满判定 | 人物分析可用 |
| **P2** | IF 分支续写 + 剧情树 | 续写可用 |
| **P3（后续）** | RAG、多用户鉴权、Celery、精细文风微调 | 非本版 |

---

## 9. 开放问题 / 待定项（可后续确认，不阻塞开发）

1. EPUB 内部结构（目录/插图/脚注）是否要保留展示。
2. 封面/简介是否从 EPUB 元数据自动提取。
3. 剧情树的 UI 呈现形式（树状图 / 折叠列表）。
4. 续写「分段生成」的段落长度与衔接策略细节。
5. Ollama 具体模型名与 GPU 配置（由用户部署环境决定，配置项已预留）。

# JKY Agent — Multi-Agent 用户洞察框架

面向"产品用户洞察"的 Multi-Agent 框架。Demo 场景：**新用户留存率下降诊断**。

## 核心架构

```
                    ┌─────────────────────────┐
                    │   Manager Agent（决策大脑） │
                    │   ReAct 循环 · 任务分发 · 汇总  │
                    └─────┬──────┬──────┬─────┘
          ┌───────────────┼──────┼──────┼───────────────┐
          ▼               ▼      ▼      ▼               ▼
   ┌──────────┐   ┌──────────┐  ┌──────────┐  ┌──────────┐
   │ 数据探索  │   │ 数据分析  │  │ 数据预测  │  │ 行业研究  │
   │ Agent    │   │ Agent    │  │ Agent    │  │ Agent    │
   └────┬─────┘   └────┬─────┘  └────┬─────┘  └────┬─────┘
        │              │             │              │
        └──────────────┴─────────────┴──────────────┘
                       │
            ┌──────────┴──────────┐
            ▼                     ▼
   ┌──────────────┐     ┌──────────────┐
   │ tool_server  │     │knowledge_svr │
   │ · 数据源(4)  │     │ · 知识库(5)  │
   │ · 分析(5)    │     │ · 语义搜索   │
   │ · 预测(4)    │     │ · 文档索引   │
   └──────────────┘     └──────────────┘
```

## 能力矩阵

| 子 Agent | 角色 | 可用工具 | 典型任务 |
|----------|------|---------|---------|
| **data_explorer** | 数据探索 | ds_list_tables, ds_get_schema, ds_query | 查表结构、拉数据、验证数据质量 |
| **analyst** | 用户分析 | retention, segmentation, funnel, trend, cohort | 留存分析、用户分群、漏斗诊断 |
| **predictor** | 预测检测 | forecast, anomaly_detection, correlation, churn | 趋势预测、异常检测、相关性分析 |
| **researcher** | 行业研究 | search_knowledge, list_sources, index_document | 搜索知识库、找行业案例 |

## 架构亮点

- **Manager ReAct 循环** — 自动判断任务复杂度，简单查询直接调工具，复杂分析委派子 Agent
- **真并行子 Agent** — 每个子 Agent 有独立的 LLM 思考循环（不是伪装的工具调用）
- **asyncio.gather 并发** — 多个子 Agent 同时启动、同时执行，互不阻塞
- **记忆压缩** — Token 级阈值 + 分层摘要再压缩 + 优先级截断，支持长对话分析
- **MCP 协议** — 工具即插即用，session_map 路由多 MCP Server
- **Mock LLM 模式** — `test_demo.py` 预设 LLM 响应，无需 API key 即可端到端跑通

## 使用场景

### 已实现的 Demo 场景

**新用户留存率下降诊断**（输入一句话，自动完成全流程）：

```
最近一周注册的新用户，次日留存率从 45% 掉到了 32%，帮我查原因并预测下周趋势
```

Agent 自动：
1. 并行委派 3 个子 Agent（数据探索 + 分析 + 研究）
2. 各子 Agent 独立调用工具，返回各自结果
3. 再委派预测 Agent，基于前序结果做趋势预测
4. 汇总输出结构化报告（数据概况 → 根因定位 → 趋势预测 → 行动建议）

### 可扩展的应用场景

| 场景 | 描述 | 需要的定制 |
|------|------|-----------|
| **用户分群运营** | 按渠道/地域/行为特征分群，输出差异化策略 | 替换 MCP 数据源 + 调整 Analyst prompt |
| **产品质量洞察** | 聚合电商评论 + 社媒 UGC，聚类分析高频问题 | 新增 NLP 工具 + 知识库文档 |
| **生产良率分析** | 批生产数据关联分析，定位良率波动根因 | 替换为 DCS/批记录数据源 + 工艺知识库 |
| **渠道投放优化** | 渠道质量评分 + 预算建议 + 效果归因 | 接广告投放 API + 新增 BI 工具 |

## 快速开始

### 环境要求

```bash
pip install openai python-dotenv mcp
```

### Mock Demo（无需 API key）

```bash
python test_demo.py
```

### 真实运行（需 DeepSeek API key）

1. 复制 `.env.example` 为 `.env`，填入 `DEEPSEEK_API_KEY`
2. 运行：

```bash
python main_agent.py
```

输入你的分析需求，Agent 启动多子 Agent 并行分析。

## 项目结构

```
JKY_AGENT/
├── main_agent.py              # Manager ReAct + 子 Agent + MCP 连接
├── memory_manager.py          # 记忆压缩（分层摘要 + 兜底截断）
├── test_demo.py               # Mock LLM Demo（预设响应脚本）
├── .env.example               # API key 模板
├── mcp_servers/
│   ├── tool_server.py         # 13 个 Mock 工具（数据源/分析/预测）
│   └── knowledge_server.py    # 3 个工具 + 5 篇预设知识文档
└── skills/
    └── user-insight.md        # 用户洞察分析标准流程（Skill）
```

## 设计决策

- MCP Server 从 4 个合并为 2 个：Demo 够用，讲清楚可拆分即可
- 子 Agent 是真 LLM 循环：不是伪装的函数调用，各自有独立思考
- 所有工具返回 Mock 数据：Demo 不依赖外部系统，开箱即跑
- 知识库用关键词匹配模拟语义搜索：零依赖，后续可升级 ChromaDB
- MockLLM 按 system prompt 关键词路由子 Agent 响应：精准演示架构能力

## License

MIT

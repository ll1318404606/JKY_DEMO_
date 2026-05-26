"""
MCP Server — 知识库服务器
Demo 版：硬编码预设文档 + 关键词匹配模拟语义搜索。
无需 ChromaDB/sentence-transformers 依赖，开箱即跑。
"""
import json
import asyncio
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("knowledge-server")

# Demo 预设知识库（模拟 ChromaDB 中的向量文档）
KNOWLEDGE_BASE = [
    {
        "source": "《2024 年移动 App 用户留存基准报告》",
        "content": "2024 年移动 App 次日留存率 benchmark：社交类 45-55%，工具类 35-45%，电商类 30-40%，内容类 40-50%。次日留存低于 30% 属于警戒线。新用户次日留存下降的 3 大常见原因：① 获客渠道质量下降（低质量流量稀释留存）② 新手引导体验差（注册后 24h 内无关键行为）③ 竞品同期大促活动拉走用户。渠道优化建议：控制付费买量占比不超过自然量的 40%，对低留存渠道设置次日留存门槛自动暂停。",
    },
    {
        "source": "《用户增长实战手册》",
        "content": "新手引导优化 Checklist：① 注册后 5 分钟内引导用户完成 1 个核心行为（Aha Moment）② 首次会话时长目标 > 3 分钟 ③ 社交邀请在注册后 24h 内触发，转化率最高。案例：某电商 App 优化新手引导后，次日留存从 31% 提升至 42%，7 日留存从 18% 提升至 26%。关键改动：首次登录后弹窗引导浏览 3 个商品、加入购物车奖励优惠券。",
    },
    {
        "source": "《广告渠道质量评估方法论》",
        "content": "不同广告渠道的用户质量差异巨大。通常 organic > 社交流量 > 搜索广告 > 信息流广告 > 激励视频。评估渠道质量的 3 个维度：① 留存率（次日/7 日/30 日）② LTV/CAC 比值 ③ 核心行为完成率。建议对每个渠道设置次日留存门槛（如 < 35% 自动预警），连续 3 天低于门槛则暂停投放。案例：某 App 砍掉 3 个低质广告渠道后，整体次日留存从 33% 回升至 41%，新增用户量下降 20% 但 DAU 反而增长 5%。",
    },
    {
        "source": "《2024 Q2 用户流失归因分析模板》",
        "content": "用户流失归因分析 5 步法：Step 1 — 确认流失的时间窗口和量级（是骤降还是持续下降）。Step 2 — 按渠道/地域/设备维度分群，定位流失集中在哪里。Step 3 — 对比流失用户 vs 留存用户的行为差异（新手引导完成率、核心行为频次）。Step 4 — 建立相关性模型，量化各因素对流失的贡献度。Step 5 — 制定干预策略并 A/B 测试验证。关键提醒：先看渠道构成变化，渠道是留存的第一层漏斗，渠道质量变了，下游所有指标都会跟着变。",
    },
    {
        "source": "《留存下降应急处理 SOP》",
        "content": "当次日留存单日下降超过 10% 时的应急处理流程：① 立即排查是否有新渠道上线或某个渠道大量放量（第一优先级）② 检查是否有 App 更新/服务端变更在同期发生 ③ 查看新手引导漏斗有无异常 ④ 确认是否有竞品大促/行业事件。临时措施：暂停表现最差的渠道投放，将预算转移到留存最高的渠道。长期策略：建立渠道质量监控看板，设置自动预警和自动暂停规则。",
    },
]


@mcp.tool()
async def search_knowledge(query: str, top_k: int = 3) -> str:
    """语义搜索知识库。query 为自然语言查询（如"新用户留存下降原因"），top_k 控制返回条数。
    搜索范围包括行业报告、增长方法论、分析模板和应急处理文档。"""
    await asyncio.sleep(0.5)
    query_lower = query.lower()
    scored = []
    for doc in KNOWLEDGE_BASE:
        content_lower = doc["content"].lower()
        score = 0.0
        # 关键词匹配权重（模拟 embedding 相似度）
        keyword_weights = {
            "留存": 0.3, "retention": 0.3, "次日": 0.3,
            "渠道": 0.3, "广告": 0.25, "流量": 0.25,
            "新手": 0.25, "引导": 0.25, "注册": 0.2,
            "下降": 0.25, "异常": 0.2, "预警": 0.2,
            "流失": 0.3, "churn": 0.3, "用户": 0.2,
            "原因": 0.2, "优化": 0.25, "趋势": 0.2,
            "预测": 0.2, "分析": 0.2, "归因": 0.2,
            "竞品": 0.2, "大促": 0.15, "应急": 0.2,
            "质量": 0.2, "benchmark": 0.2, "指标": 0.15,
        }
        for kw, weight in keyword_weights.items():
            if kw in query_lower and kw in content_lower:
                score += weight
        # 保底分数
        score = max(score, 0.45)
        scored.append({
            "source": doc["source"],
            "snippet": doc["content"][:250] + "...",
            "relevance": round(min(score, 1.0), 2),
        })
    scored.sort(key=lambda x: x["relevance"], reverse=True)
    return json.dumps(scored[:top_k], ensure_ascii=False)


@mcp.tool()
async def index_document(content: str, source: str = "") -> str:
    """索引新文档到知识库。content 为文档正文，source 为来源标签（如"分析报告2026Q1"）。"""
    await asyncio.sleep(0.2)
    KNOWLEDGE_BASE.append({"source": source or "user_upload", "content": content})
    return json.dumps({"status": "indexed", "source": source, "char_count": len(content)}, ensure_ascii=False)


@mcp.tool()
async def list_sources() -> str:
    """列出知识库中已索引的所有来源。"""
    await asyncio.sleep(0.2)
    sources = [{"source": doc["source"], "chars": len(doc["content"])} for doc in KNOWLEDGE_BASE]
    return json.dumps(sources, ensure_ascii=False)


if __name__ == "__main__":
    import asyncio as _asyncio
    _asyncio.run(mcp.run_stdio_async())

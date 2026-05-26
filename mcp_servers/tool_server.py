"""
MCP Server — 工具服务器（数据源 + 分析 + 预测）
每个工具返回预设 Mock 数据，支撑 Demo：「新用户次日留存率从 45% 掉到 32%」
"""
import json
import time
import asyncio
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("tool-server")


# ═══════════════════════════════════════════════════════════════
# [datasource] 数据源工具 (ds_)
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
async def ds_connect(type: str, config: str) -> str:
    """连接数据源。type 可选 MySQL/PostgreSQL/CSV/API，config 为连接配置 JSON。连接成功后即可使用其他 ds_ 工具。"""
    await asyncio.sleep(0.3)
    return json.dumps({"status": "connected", "type": type, "message": f"已连接到 {type} 数据源"}, ensure_ascii=False)


@mcp.tool()
async def ds_list_tables() -> str:
    """列出当前数据源中所有可用的表/集合名称。"""
    await asyncio.sleep(0.3)
    tables = [
        {"name": "users", "rows": 128000, "description": "用户基础信息表"},
        {"name": "events", "rows": 2450000, "description": "用户行为事件日志"},
        {"name": "orders", "rows": 89000, "description": "订单记录"},
        {"name": "retention_daily", "rows": 365, "description": "每日留存率汇总"},
    ]
    return json.dumps(tables, ensure_ascii=False)


@mcp.tool()
async def ds_get_schema(table: str) -> str:
    """获取指定表的结构（字段名 + 类型 + 说明）。table 为表名。"""
    await asyncio.sleep(0.2)
    schemas = {
        "users": [
            {"field": "user_id", "type": "INT", "desc": "用户唯一 ID"},
            {"field": "register_date", "type": "DATE", "desc": "注册日期"},
            {"field": "channel", "type": "VARCHAR", "desc": "获客渠道（organic/ad/tiktok/wechat）"},
            {"field": "city_tier", "type": "VARCHAR", "desc": "城市等级（T1/T2/T3/T4）"},
            {"field": "device", "type": "VARCHAR", "desc": "设备类型（iOS/Android）"},
        ],
        "events": [
            {"field": "event_id", "type": "INT", "desc": "事件 ID"},
            {"field": "user_id", "type": "INT", "desc": "用户 ID"},
            {"field": "event_type", "type": "VARCHAR", "desc": "事件类型（register/login/click/purchase）"},
            {"field": "event_time", "type": "DATETIME", "desc": "事件发生时间"},
        ],
        "orders": [
            {"field": "order_id", "type": "INT", "desc": "订单 ID"},
            {"field": "user_id", "type": "INT", "desc": "用户 ID"},
            {"field": "amount", "type": "DECIMAL", "desc": "订单金额"},
            {"field": "order_date", "type": "DATE", "desc": "下单日期"},
        ],
        "retention_daily": [
            {"field": "date", "type": "DATE", "desc": "日期"},
            {"field": "cohort_date", "type": "DATE", "desc": "新用户注册日期"},
            {"field": "day_1_retention", "type": "FLOAT", "desc": "次日留存率"},
            {"field": "day_7_retention", "type": "FLOAT", "desc": "7 日留存率"},
            {"field": "day_30_retention", "type": "FLOAT", "desc": "30 日留存率"},
            {"field": "new_user_count", "type": "INT", "desc": "当日新用户数"},
        ],
    }
    if table not in schemas:
        return json.dumps({"error": f"表 {table} 不存在"}, ensure_ascii=False)
    return json.dumps(schemas[table], ensure_ascii=False)


@mcp.tool()
async def ds_query(sql_or_params: str) -> str:
    """执行 SQL 查询，返回 Mock 结果。sql_or_params 为 SQL 语句或查询参数。"""
    await asyncio.sleep(0.4)
    # Mock: 最近 14 天新用户次日留存数据
    data = {
        "query": sql_or_params[:60] + "...",
        "columns": ["cohort_date", "new_users", "day1_retention_pct", "day7_retention_pct", "main_channel"],
        "rows": [
            ["2026-05-11", 1243, 45.2, 28.5, "organic"],
            ["2026-05-12", 1187, 44.8, 27.9, "organic"],
            ["2026-05-13", 1302, 45.5, 28.1, "organic"],
            ["2026-05-14", 1256, 44.1, 27.3, "tiktok"],
            ["2026-05-15", 1198, 43.2, 26.8, "tiktok"],
            ["2026-05-16", 1401, 42.5, 25.4, "tiktok"],
            ["2026-05-17", 1356, 40.1, 23.9, "tiktok"],
            ["2026-05-18", 1512, 38.7, 22.1, "tiktok"],
            ["2026-05-19", 1623, 36.2, 20.5, "ad"],
            ["2026-05-20", 1487, 35.8, 20.1, "ad"],
            ["2026-05-21", 1702, 34.5, 18.9, "ad"],
            ["2026-05-22", 1598, 33.1, 17.8, "ad"],
            ["2026-05-23", 1680, 32.4, 17.2, "ad"],
            ["2026-05-24", 1725, 32.0, 16.5, "ad"],
        ],
        "row_count": 14,
        "note": "Mock 数据 — 展示新用户次日留存从 45% 下降到 32% 的趋势，渠道从 organic 逐渐变成 ad 为主",
    }
    return json.dumps(data, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# [analysis] 分析工具 (an_)
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
async def an_user_segmentation(criteria: str, timeframe: str) -> str:
    """用户分群分析。criteria 为分群维度（如 channel/city_tier/device），timeframe 为时间范围（如 last_7d/last_30d）。返回各群组用户数 + 关键指标对比。"""
    await asyncio.sleep(0.4)
    result = {
        "dimension": criteria,
        "timeframe": timeframe,
        "segments": [
            {"segment": "organic", "user_count": 3200, "day1_retention": 46.5, "day7_retention": 29.2, "arpu": 18.50},
            {"segment": "tiktok", "user_count": 4800, "day1_retention": 41.3, "day7_retention": 24.1, "arpu": 12.30},
            {"segment": "ad", "user_count": 8500, "day1_retention": 32.8, "day7_retention": 17.5, "arpu": 8.20},
            {"segment": "wechat", "user_count": 1800, "day1_retention": 44.0, "day7_retention": 27.8, "arpu": 15.60},
        ],
        "insight": "ad 渠道用户量最大但留存和 ARPU 最低，近 7 天 ad 渠道占比从 15% 飙升到 55%，拉低了整体留存率。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def an_retention_analysis(cohort: str, period: str) -> str:
    """留存分析。cohort 为群组定义（如 new_users_last_7d），period 为观察周期（如 day1/day7/day30）。返回留存曲线数据。"""
    await asyncio.sleep(0.4)
    result = {
        "cohort": "2026-05-18 ~ 2026-05-24 新注册用户",
        "period": period,
        "current_cohort": {
            "day1": 32.0,
            "day3": 22.5,
            "day7": 16.5,
        },
        "previous_cohort": {
            "day1": 45.0,
            "day3": 34.2,
            "day7": 28.0,
        },
        "drop_pct": {
            "day1": -28.9,
            "day3": -34.2,
            "day7": -41.1,
        },
        "note": "最近 7 天 vs 前 7 天：次日留存下降 28.9%，7 日留存下降 41.1%。留存降幅随天数递增，说明不是单日波动，而是结构性变化。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def an_funnel_analysis(steps: str, timeframe: str) -> str:
    """漏斗转化分析。steps 为漏斗步骤（逗号分隔，如 注册→登录→首次购买→复购），timeframe 为时间范围。返回每步转化率。"""
    await asyncio.sleep(0.4)
    result = {
        "timeframe": timeframe,
        "funnel": [
            {"step": "注册", "users": 1680, "rate": "100%"},
            {"step": "登录", "users": 1520, "rate": "90.5%"},
            {"step": "首次点击", "users": 1108, "rate": "65.9%"},
            {"step": "首次购买", "users": 235, "rate": "14.0%"},
            {"step": "复购", "users": 72, "rate": "4.3%"},
        ],
        "benchmark": [
            {"step": "注册→登录", "current": "90.5%", "normal": "93%"},
            {"step": "登录→首次点击", "current": "65.9%", "normal": "78%"},
            {"step": "首次点击→购买", "current": "14.0%", "normal": "18%"},
        ],
        "insight": "登录→首次点击转化率（65.9%）低于正常水平（78%），说明新手引导或首页体验可能有问题。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def an_trend_analysis(metric: str, timeframe: str) -> str:
    """趋势分析。metric 为指标名（如 retention/arpu/dau），timeframe 为时间范围。返回每日趋势数据。"""
    await asyncio.sleep(0.4)
    result = {
        "metric": metric,
        "timeframe": timeframe,
        "daily": [
            {"date": "2026-05-11", "day1_retention": 45.2, "new_users": 1243, "ad_channel_ratio": 0.08},
            {"date": "2026-05-14", "day1_retention": 44.1, "new_users": 1256, "ad_channel_ratio": 0.12},
            {"date": "2026-05-17", "day1_retention": 40.1, "new_users": 1356, "ad_channel_ratio": 0.25},
            {"date": "2026-05-20", "day1_retention": 35.8, "new_users": 1487, "ad_channel_ratio": 0.42},
            {"date": "2026-05-24", "day1_retention": 32.0, "new_users": 1725, "ad_channel_ratio": 0.55},
        ],
        "correlation": "ad 渠道占比与次日留存率呈负相关 (r = -0.96)，ad 渠道占比从 8% 升至 55%，同期留存从 45% 降至 32%。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def an_cohort_comparison(groups: str, metric: str) -> str:
    """群组对比分析。groups 为对比维度（如 channel/tier），metric 为对比指标（如 retention/arpu）。返回各群组指标对比。"""
    await asyncio.sleep(0.4)
    result = {
        "metric": metric,
        "groups": groups,
        "comparison": [
            {"group": "organic", "day1_retention": 46.5, "day7_retention": 29.2, "ltv_7d": 18.5},
            {"group": "tiktok", "day1_retention": 41.3, "day7_retention": 24.1, "ltv_7d": 12.3},
            {"group": "ad", "day1_retention": 32.8, "day7_retention": 17.5, "ltv_7d": 8.2},
            {"group": "wechat", "day1_retention": 44.0, "day7_retention": 27.8, "ltv_7d": 15.6},
        ],
        "insight": "ad 渠道次日留存（32.8%）比 organic（46.5%）低 13.7 个百分点。ad 渠道新用户占比上升导致整体留存下降。",
    }
    return json.dumps(result, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# [prediction] 预测工具 (pr_)
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
async def pr_churn_prediction(segment: str, horizon: str) -> str:
    """流失风险预测。segment 为目标用户群，horizon 为预测周期（如 next_7d/next_30d）。返回流失风险评分和高风险用户特征。"""
    await asyncio.sleep(0.4)
    result = {
        "segment": segment,
        "horizon": horizon,
        "overall_risk": "HIGH",
        "predicted_churn_rate": "38.5%",
        "high_risk_factors": [
            {"factor": "注册后 24h 内无核心行为", "risk_contribution": 0.35},
            {"factor": "ad 渠道来源", "risk_contribution": 0.28},
            {"factor": "首日无社交互动", "risk_contribution": 0.22},
            {"factor": "设备为低端 Android", "risk_contribution": 0.15},
        ],
        "high_risk_user_count": 652,
        "note": "若不干预，预计下周新用户流失率将从当前 32% 进一步降至 28% 左右。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def pr_forecast_metric(metric: str, horizon: str) -> str:
    """指标趋势预测。metric 为指标名，horizon 为预测周期（如 next_7d/next_30d）。基于历史数据外推未来值。"""
    await asyncio.sleep(0.4)
    result = {
        "metric": metric,
        "horizon": horizon,
        "current_value": 32.0,
        "forecast": [
            {"date": "2026-05-26", "predicted": 30.5, "lower_bound": 28.0, "upper_bound": 33.0},
            {"date": "2026-05-27", "predicted": 29.8, "lower_bound": 26.5, "upper_bound": 33.1},
            {"date": "2026-05-28", "predicted": 29.2, "lower_bound": 25.0, "upper_bound": 33.4},
            {"date": "2026-05-29", "predicted": 28.5, "lower_bound": 23.5, "upper_bound": 33.5},
            {"date": "2026-05-30", "predicted": 28.0, "lower_bound": 22.0, "upper_bound": 34.0},
            {"date": "2026-05-31", "predicted": 27.5, "lower_bound": 21.0, "upper_bound": 34.0},
            {"date": "2026-06-01", "predicted": 27.0, "lower_bound": 20.0, "upper_bound": 34.0},
        ],
        "trend": "下降",
        "insight": "若不调整 ad 渠道投放策略，次日留存预计将在下周跌破 28%。置信区间较宽，建议尽快干预。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def pr_anomaly_detection(metric: str, timeframe: str) -> str:
    """异常检测。metric 为指标名，timeframe 为时间范围。返回检测到的异常点及可能原因。"""
    await asyncio.sleep(0.4)
    result = {
        "metric": metric,
        "timeframe": timeframe,
        "anomalies": [
            {
                "date": "2026-05-16",
                "actual": 42.5,
                "expected": 44.8,
                "deviation": -2.3,
                "severity": "warning",
                "possible_cause": "tiktok 渠道投放量开始增加",
            },
            {
                "date": "2026-05-18",
                "actual": 38.7,
                "expected": 44.5,
                "deviation": -5.8,
                "severity": "critical",
                "possible_cause": "ad 渠道大量投放，低质量流量涌入",
            },
            {
                "date": "2026-05-21",
                "actual": 34.5,
                "expected": 44.2,
                "deviation": -9.7,
                "severity": "critical",
                "possible_cause": "ad 渠道占比超过 50%，整体留存被严重稀释",
            },
        ],
        "summary": "5 月 16 日起出现持续下降异常，与 ad 渠道投放量增长同步。建议暂停 ad 渠道或优化投放定向。",
    }
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
async def pr_correlation_analysis(metrics: str) -> str:
    """指标相关性分析。metrics 为逗号分隔的指标列表。返回相关性矩阵和驱动因素排序。"""
    await asyncio.sleep(0.4)
    result = {
        "target": "day1_retention",
        "correlations": [
            {"factor": "ad_channel_ratio", "coefficient": -0.96, "p_value": 0.001, "significance": "extremely significant"},
            {"factor": "new_user_count", "coefficient": -0.82, "p_value": 0.003, "significance": "highly significant"},
            {"factor": "avg_onboarding_time_sec", "coefficient": -0.71, "p_value": 0.01, "significance": "significant"},
            {"factor": "first_click_within_1h_pct", "coefficient": 0.78, "p_value": 0.005, "significance": "highly significant"},
            {"factor": "social_invite_count", "coefficient": 0.65, "p_value": 0.02, "significance": "significant"},
        ],
        "insight": "ad 渠道占比是留存下降的第一驱动因素（r = -0.96）。次要因素包括新用户增长过快导致服务稀释、新手引导体验下降。",
    }
    return json.dumps(result, ensure_ascii=False)


if __name__ == "__main__":
    import asyncio as _asyncio
    _asyncio.run(mcp.run_stdio_async())

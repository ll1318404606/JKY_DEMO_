"""
JKY Agent — 用户洞察 Agent（Demo 版）
架构：Manager ReAct + 2 MCP Server + 4 子 Agent + 并行工具调用 + 记忆压缩

MCP Server：
  - tool_server      — 数据源(4) + 分析(5) + 预测(4)，共 13 个 Mock 工具
  - knowledge_server — 知识库(3)，含预设文档

子 Agent（真并行 — 各自独立 LLM 循环）：
  - data_explorer → tool_server(ds_*)
  - analyst       → tool_server(ds_* + an_*) + knowledge_server
  - predictor     → tool_server(pr_*)
  - researcher    → knowledge_server
"""
import sys
import json
import os
import asyncio
from contextlib import AsyncExitStack
from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession
from memory_manager import MemoryManager

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════

def sanitize_string(text: str) -> str:
    """清除 surrogate 字符，防止 JSON 序列化报错"""
    return text.encode("utf-8", errors="surrogateescape").decode("utf-8", errors="replace")


def sanitize_tool_def(tool_def: dict) -> dict:
    """递归清理工具定义中所有字符串的 surrogate 字符"""
    if isinstance(tool_def, dict):
        return {k: sanitize_tool_def(v) for k, v in tool_def.items()}
    elif isinstance(tool_def, list):
        return [sanitize_tool_def(item) for item in tool_def]
    elif isinstance(tool_def, str):
        return sanitize_string(tool_def)
    return tool_def


async def load_mcp_tools(session: ClientSession) -> list[dict]:
    """从 MCP Server 动态拉取工具，转 OpenAI function calling 格式"""
    tools = await session.list_tools()
    openai_tools = []
    for tool in tools.tools:
        raw_def = {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.inputSchema,
            },
        }
        # JSON 往返清除 surrogate 字符（inputSchema 可能含无效 unicode）
        json_str = json.dumps(raw_def, ensure_ascii=False)
        clean_str = sanitize_string(json_str)
        tool_def = json.loads(clean_str)
        openai_tools.append(sanitize_tool_def(tool_def))
    return openai_tools


# ═══════════════════════════════════════════════════════════════
# 子 Agent 定义
# ═══════════════════════════════════════════════════════════════

SUB_AGENT_PROMPTS = {
    "data_explorer": (
        "你是数据探索 Agent。你的任务只有一件：探索数据源。\n"
        "工作流程：先用 ds_list_tables 查看有哪些表 → 用 ds_get_schema 了解关键表结构 → 用 ds_query 拉取需要的数据。\n"
        "完成任务后直接返回数据摘要（包含行数、关键字段、数据范围），不要闲聊。用中文。"
    ),
    "analyst": (
        "你是产品数据分析 Agent。你的任务是做用户行为分析。\n"
        "可用分析类型：an_retention_analysis（留存）、an_user_segmentation（分群）、an_funnel_analysis（漏斗）、an_trend_analysis（趋势）、an_cohort_comparison（群组对比）。\n"
        "分析前先用 search_knowledge 搜索相关 benchmark 和方法论，再拉数据执行分析。\n"
        "最后给出：现象总结 + 数据支撑 + 可能原因。用中文。"
    ),
    "predictor": (
        "你是数据预测 Agent。你的任务是做量化预测和异常检测。\n"
        "可用工具：pr_forecast_metric（趋势预测）、pr_anomaly_detection（异常检测）、pr_correlation_analysis（相关性分析）、pr_churn_prediction（流失预测）。\n"
        "先做 anomaly_detection 找异常点 → correlation_analysis 找驱动因素 → forecast_metric 预测趋势。\n"
        "输出：预测值 + 置信区间 + 关键风险因子。用中文。"
    ),
    "researcher": (
        "你是行业研究 Agent。你的任务是搜索知识库找到相关案例、方法论和行业数据。\n"
        "工具：search_knowledge（语义搜索）、list_sources（查看已有来源）。\n"
        "多角度搜索（用不同关键词），交叉验证信息，给出综合洞察。\n"
        "输出：关键发现（引用来源）+ 可借鉴的案例 + 行动建议。用中文。"
    ),
}

# 子 Agent 可用的工具名前缀
SUB_AGENT_TOOL_FILTERS = {
    "data_explorer": lambda name: name.startswith("ds_"),
    "analyst": lambda name: name.startswith("ds_") or name.startswith("an_") or name == "search_knowledge",
    "predictor": lambda name: name.startswith("pr_") or name == "ds_query",
    "researcher": lambda name: name in ("search_knowledge", "list_sources", "index_document"),
}


async def run_sub_agent(
    client: OpenAI,
    session_map: dict[str, ClientSession],
    agent_type: str,
    task: str,
    all_tools: list[dict],
    max_turns: int = 5,
) -> str:
    """子 Agent 独立 ReAct 循环，使用过滤后的工具子集，工具调用并行执行"""
    system_prompt = SUB_AGENT_PROMPTS.get(agent_type, SUB_AGENT_PROMPTS["analyst"])
    tool_filter = SUB_AGENT_TOOL_FILTERS.get(agent_type, lambda n: True)

    # 过滤工具
    sub_tools = [t for t in all_tools if tool_filter(t["function"]["name"])]
    tool_names = [t["function"]["name"] for t in sub_tools]

    print(f"  [子Agent:{agent_type}] 启动, 工具({len(sub_tools)}): {tool_names}")

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task},
    ]

    for turn in range(max_turns):
        print(f"  [子Agent:{agent_type} 第{turn+1}轮]")

        response = client.chat.completions.create(
            model="deepseek-chat",
            max_tokens=1024,
            messages=messages,
            tools=sub_tools,
        )

        msg = response.choices[0].message

        if msg.tool_calls:
            messages.append(msg.model_dump())

            async def exec_sub_tool(tc):
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                print(f"    [{agent_type}] 🔧 {name}({str(args)[:80]})")
                if name in session_map:
                    result_obj = await session_map[name].call_tool(name, arguments=args)
                    result_text = sanitize_string(result_obj.content[0].text)
                else:
                    result_text = f"错误: 工具 {name} 不在可用列表中"
                print(f"    [{agent_type}] 📥 {result_text[:120]}")
                return {"role": "tool", "tool_call_id": tc.id, "content": result_text}

            tasks = [exec_sub_tool(tc) for tc in msg.tool_calls]
            results = await asyncio.gather(*tasks)
            messages.extend(results)
        else:
            content = msg.content or ""
            print(f"  [子Agent:{agent_type}] ✅ 完成: {content[:150]}")
            return content

    return f"[{agent_type}] 达到最大轮数({max_turns})，任务未完成"


# ═══════════════════════════════════════════════════════════════
# Manager — 本地工具
# ═══════════════════════════════════════════════════════════════

async def delegate_sub_agent(
    client: OpenAI,
    session_map: dict,
    all_mcp_tools: list[dict],
    agent_type: str,
    task: str,
) -> str:
    """本地工具：委派子 Agent，启动独立 LLM 循环"""
    if agent_type not in SUB_AGENT_PROMPTS:
        return f"错误: 未知的子 Agent 类型 '{agent_type}'。可选: {list(SUB_AGENT_PROMPTS.keys())}"
    return await run_sub_agent(client, session_map, agent_type, task, all_mcp_tools)


DELEGATE_TOOL_DEF = {
    "type": "function",
    "function": {
        "name": "delegate_sub_agent",
        "description": (
            "委派复杂分析任务给子 Agent（子 Agent 有自己的思考循环，可以调用多个工具）。"
            "agent_type 可选: data_explorer(探索数据源,查表和数据)、analyst(用户分群/留存/漏斗/趋势分析)、"
            "predictor(流失预测/异常检测/相关性分析)、researcher(搜索知识库找案例和方法论)。"
            "task 为具体任务描述，应包含要查什么、时间范围、分析维度等参数。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "agent_type": {
                    "type": "string",
                    "enum": ["data_explorer", "analyst", "predictor", "researcher"],
                    "description": "子 Agent 类型",
                },
                "task": {
                    "type": "string",
                    "description": "委派给子 Agent 的具体任务，含参数和期望输出",
                },
            },
            "required": ["agent_type", "task"],
        },
    },
}


# ═══════════════════════════════════════════════════════════════
# Manager ReAct 循环
# ═══════════════════════════════════════════════════════════════

def build_manager_system_prompt(skill_content: str = "") -> str:
    base = (
        "你是用户洞察 Manager Agent，负责分析产品用户数据、诊断问题、预测趋势。\n\n"
        "## 工作方式\n"
        "复杂任务委派给子 Agent 执行，简单任务直接调用工具。每个子 Agent 有独立的思考能力和专属工具集。\n\n"
        "## 子 Agent\n"
        "- data_explorer: 探索数据源（查表结构、拉数据、验证数据质量）\n"
        "- analyst: 用户分析（分群、留存、漏斗、趋势、群组对比）\n"
        "- predictor: 预测与检测（流失预测、趋势预测、异常检测、相关性分析）\n"
        "- researcher: 知识库搜索（行业报告、案例、方法论）\n\n"
        "## 核心原则\n"
        "1. 分析类问题：先用 data_explorer 了解数据，再用 analyst 做分析，最后 predictor 做预测\n"
        "2. 如果多个子 Agent 的任务互相独立，在一次回复中同时委派（多个 tool_call 会并行执行）\n"
        "3. 汇总子 Agent 结果时，按「数据概况 → 根因分析 → 趋势预测 → 行动建议」组织\n"
        "4. 每个结论必须有具体数字支撑\n"
        "5. 用中文回答\n\n"
        "## 可直接调用的工具\n"
        "除了委派子 Agent，你也可以直接调用 ds_/an_/pr_/search_knowledge 等工具做简单查询。"
    )
    if skill_content:
        base += f"\n\n## 分析流程参考\n{skill_content}"
    return base


async def run_manager_loop(
    client: OpenAI,
    session_map: dict[str, ClientSession],
    all_mcp_tools: list[dict],
    user_input: str,
    memory: MemoryManager,
    system_prompt: str,
    max_turns: int = 8,
) -> str | None:
    """Manager ReAct 循环：委派子 Agent + 直接工具调用，支持并行执行"""

    all_tools = all_mcp_tools + [DELEGATE_TOOL_DEF]

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_input},
    ]

    for turn in range(max_turns):
        print(f"\n{'─'*50}")
        print(f"[Manager 第{turn+1}轮]")

        if memory.should_compress(messages):
            old_len = len(messages)
            sys_msg = messages[0]
            compacted = memory.manage(messages[1:])
            messages = [sys_msg] + compacted
            print(f"  [记忆压缩] {old_len} → {len(messages)} 条")

        response = client.chat.completions.create(
            model="deepseek-chat",
            max_tokens=1024,
            messages=messages,
            tools=all_tools,
        )

        msg = response.choices[0].message

        if msg.tool_calls:
            messages.append(msg.model_dump())

            async def execute_tool(tc):
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}

                if name == "delegate_sub_agent":
                    agent_type = args.get("agent_type", "analyst")
                    task = args.get("task", "")
                    print(f"\n  >>> 委派 {agent_type}: {task[:100]}")
                    result = await delegate_sub_agent(client, session_map, all_mcp_tools, agent_type, task)
                    print(f"  <<< {agent_type} 返回 ({len(result)} 字符)")
                    return {"role": "tool", "tool_call_id": tc.id, "content": f"[子Agent {agent_type} 结果]\n{result}"}

                elif name in session_map:
                    print(f"  🔧 {name}({str(args)[:100]})")
                    result_obj = await session_map[name].call_tool(name, arguments=args)
                    result_text = sanitize_string(result_obj.content[0].text)
                    print(f"  📥 {result_text[:150]}")
                    return {"role": "tool", "tool_call_id": tc.id, "content": result_text}

                else:
                    return {"role": "tool", "tool_call_id": tc.id, "content": f"错误: 未找到工具 {name}"}

            if len(msg.tool_calls) > 1:
                print(f"  ⚡ 并行执行 {len(msg.tool_calls)} 个工具调用...")

            tasks = [execute_tool(tc) for tc in msg.tool_calls]
            results = await asyncio.gather(*tasks)
            messages.extend(results)
        else:
            content = msg.content or ""
            print(f"\n{'='*50}")
            print(f"[Manager 最终回答]")
            print(f"{'='*50}")
            print(content)
            messages.append({"role": "assistant", "content": content})
            return content

    print("\n[Manager] 达到最大轮数")
    return None


# ═══════════════════════════════════════════════════════════════
# 启动入口
# ═══════════════════════════════════════════════════════════════

async def connect_mcp_server(exit_stack: AsyncExitStack, script_path: str) -> ClientSession | None:
    """连接单个 MCP Server，返回 session。使用 AsyncExitStack 管理生命周期。"""
    python_exe = os.getenv("PYTHON_EXE", sys.executable)
    try:
        transport = await exit_stack.enter_async_context(
            stdio_client(StdioServerParameters(command=python_exe, args=[script_path]))
        )
        read, write = transport
        session = await exit_stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        return session
    except Exception as e:
        print(f"  [错误] 连接失败 {script_path}: {e}")
        return None


async def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    exit_stack = AsyncExitStack()

    # LLM 客户端
    client = OpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )

    # 连接 MCP Server
    print("正在连接 MCP Server...")
    tool_session = await connect_mcp_server(exit_stack, os.path.join(base_dir, "mcp_servers/tool_server.py"))
    knowledge_session = await connect_mcp_server(exit_stack, os.path.join(base_dir, "mcp_servers/knowledge_server.py"))

    # 构建 session_map: tool_name → session
    session_map: dict[str, ClientSession] = {}
    all_mcp_tools: list[dict] = []

    if tool_session:
        tools = await load_mcp_tools(tool_session)
        for t in tools:
            session_map[t["function"]["name"]] = tool_session
        all_mcp_tools.extend(tools)
        print(f"  tool_server: {len(tools)} 个工具 {[t['function']['name'] for t in tools]}")

    if knowledge_session:
        tools = await load_mcp_tools(knowledge_session)
        for t in tools:
            session_map[t["function"]["name"]] = knowledge_session
        all_mcp_tools.extend(tools)
        print(f"  knowledge_server: {len(tools)} 个工具 {[t['function']['name'] for t in tools]}")

    print(f"共 {len(all_mcp_tools)} 个 MCP 工具 + 1 个委派工具 (delegate_sub_agent)")
    print(f"session_map 路由表: {len(session_map)} 条")

    # 加载 Skill
    skill_content = ""
    skill_path = os.path.join(base_dir, "skills", "user-insight.md")
    if os.path.exists(skill_path):
        try:
            with open(skill_path, "r", encoding="utf-8") as f:
                skill_content = f.read()
            print(f"已加载 Skill: user-insight.md ({len(skill_content)} 字符)")
        except Exception as e:
            print(f"  [警告] 加载 Skill 失败: {e}")

    system_prompt = build_manager_system_prompt(skill_content)
    memory = MemoryManager(max_tokens=8000)

    print("=" * 50)
    print("JKY Agent 已就绪 — 用户洞察助手")
    print("子 Agent: data_explorer / analyst / predictor / researcher")
    print("Demo 试试: 最近一周注册的新用户，次日留存率从 45% 掉到了 32%，帮我查原因并预测下周趋势")
    print("输入 exit 退出")
    print("=" * 50)

    # 对话循环
    try:
        while True:
            try:
                user_input = input("\n你: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break

            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q"):
                print("再见！")
                break

            await run_manager_loop(client, session_map, all_mcp_tools, user_input, memory, system_prompt)

    finally:
        print("\n正在关闭 MCP 连接...")
        await exit_stack.aclose()
        print("已关闭。")


if __name__ == "__main__":
    asyncio.run(main())

"""
Demo 测试脚本 — Mock LLM 模式，不依赖 API key 端到端演示完整流程。
预设每一步 LLM 的响应，展示 Multi-Agent 委派、并行工具调用、记忆压缩等架构能力。
"""
import asyncio
import sys
import os
import json
import time
import copy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from memory_manager import MemoryManager
from main_agent import (
    load_mcp_tools, build_manager_system_prompt,
    run_sub_agent, sanitize_string, SUB_AGENT_PROMPTS, SUB_AGENT_TOOL_FILTERS,
    connect_mcp_server, AsyncExitStack, OpenAI
)
from dotenv import load_dotenv
load_dotenv()


# ═══════════════════════════════════════════════════════════════
# Mock LLM Client: 按预设脚本返回响应，不调真实 API
# ═══════════════════════════════════════════════════════════════

class MockLLM:
    """模拟 LLM，按预设序列返回响应。脚本耗尽后用真实 API。"""

    def __init__(self, real_client=None):
        self.real_client = real_client
        self.manager_turn = 0
        self.script = self._build_script()

    def _build_script(self):
        """Manager 专用预设响应脚本"""
        return [
            # Turn 1: 同时委派 3 个子 Agent
            MockResponse(tool_calls=[
                MockToolCall("delegate_sub_agent", {
                    "agent_type": "data_explorer",
                    "task": "查最近一周（2026-05-18 ~ 2026-05-24）注册的新用户数据：表结构、数据量和每日留存趋势",
                }),
                MockToolCall("delegate_sub_agent", {
                    "agent_type": "analyst",
                    "task": "分析最近一周新用户的留存情况：对比前一周的留存曲线变化，做渠道分群和趋势分析",
                }),
                MockToolCall("delegate_sub_agent", {
                    "agent_type": "researcher",
                    "task": "搜索知识库：新用户留存下降的常见原因、行业benchmark、优化案例",
                }),
            ]),
            # Turn 2: 委派 predictor
            MockResponse(tool_calls=[
                MockToolCall("delegate_sub_agent", {
                    "agent_type": "predictor",
                    "task": "基于当前数据预测下周新用户留存趋势，做异常检测和相关性分析，输出关键驱动因素",
                }),
            ]),
            # Turn 3: 汇总输出最终报告
            MockResponse(content="""## 新用户留存率下降诊断报告

### 📊 数据概况
- 时间范围：2026-05-18 ~ 2026-05-24（最近 7 天）
- 新用户总数：11,327 人
- 次日留存率：45.2% → 32.0%（下降 13.2 个百分点）
- 7 日留存率：28.5% → 16.5%（下降 12.0 个百分点）

### 🔍 根因定位

**第一驱动因素：ad 渠道低质量流量稀释（相关性 r = -0.96）**
- ad 渠道新用户占比从 8% 飙升至 55%（+47pp）
- ad 渠道次日留存仅 32.8%，远低于 organic 的 46.5%
- 同期新增用户量增长 39%（1243→1725），但增量来自低质渠道

**次要因素：新手引导转化下降**
- 登录→首次点击转化率 65.9%，低于行业正常水平 78%
- 注册后 24h 内无核心行为是流失预测的第一风险因子（贡献度 35%）

### 📈 趋势预测（下周）

| 日期 | 预测次日留存 | 置信区间 |
|------|-------------|---------|
| 05/26 | 30.5% | 28.0% - 33.0% |
| 05/28 | 29.2% | 25.0% - 33.4% |
| 06/01 | 27.0% | 20.0% - 34.0% |

若不干预，下周留存预计跌破 28%（置信度 70%）。

### 💡 行动建议

1. **立即**：对 ad 渠道设置次日留存门槛（< 35% 自动暂停），将预算转向 organic/wechat
2. **短期**：优化新手引导流程——注册后 5 分钟内引导首个核心行为，目标将登录→首次点击转化率从 65.9% 提升至 75%
3. **中期**：建立渠道质量监控看板，设置自动预警规则（留存连续 2 天下降 > 5% → 告警）

> 参考案例：某 App 砍掉 3 个低质广告渠道后，整体次日留存从 33% 回升至 41%，DAU 反而增长 5%。"""),
        ]

    def _is_manager(self, messages):
        """判断是否为 Manager 调用（非子 Agent）"""
        if messages:
            sys_msg = str(messages[0].get("content", ""))
            return "你是用户洞察 Manager Agent" in sys_msg
        return False

    @property
    def chat(self):
        return self

    @property
    def completions(self):
        return self

    def create(self, model, messages, tools=None, max_tokens=1024, **kwargs):
        sys_msg = str(messages[0].get("content", "")) if messages else ""

        # ── Manager 调用：使用预设脚本 ──
        if self._is_manager(messages):
            if self.manager_turn < len(self.script):
                resp = self.script[self.manager_turn]
                self.manager_turn += 1
                msg = resp.choices[0].message
                label = f"{len(msg.tool_calls)} tool_calls" if msg.tool_calls else f"text ({len(msg.content or '')} chars)"
                print(f"  [Mock LLM Manager #{self.manager_turn}] {label}")
                return resp
            print(f"  [Mock LLM Manager] 脚本耗尽")
            return MockResponse(content="分析完成。")

        # ── 子 Agent 调用：返回该子 Agent 的预设结果 ──
        if tools:
            if "你是数据探索" in sys_msg:
                print(f"  [Mock LLM data_explorer] text")
                return MockResponse(content="数据探索完成：查到了 users、events、retention_daily 三张表，最近 7 天注册新用户 11327 人，次日留存逐日下降（45%→32%）。")
            elif "你是产品数据分析" in sys_msg:
                print(f"  [Mock LLM analyst] text")
                return MockResponse(content="分析完成：最近 7 天次日留存均值 34.7%（前一周 44.3%），降幅最大在 5/18-5/20 期间。渠道维度：ad 渠道占比从 8% 升至 55%，ad 渠道次日留存仅 32.8%，是拉低整体留存的主因。登录→首次点击转化率 65.9%，低于行业 78% 的正常水平。")
            elif "你是数据预测" in sys_msg:
                print(f"  [Mock LLM predictor] text")
                return MockResponse(content="预测完成：若不干预，下周次日留存预计继续下降至 27-28%（95% CI: 20-34%）。关键驱动因素：ad 渠道占比（r=-0.96）、新手引导完成率（r=0.78）。5/18 起检测到持续异常。")
            elif "你是行业研究" in sys_msg:
                print(f"  [Mock LLM researcher] text")
                return MockResponse(content="研究完成：知识库搜索到 3 篇相关文档。①《留存基准报告》：次日留存 <30% 为警戒线，ad 渠道留存偏低是常见问题。②《用户增长手册》：优化新手引导可将次日留存提升 11pp。③《渠道质量方法论》：砍掉低质渠道后留存回升案例（33%→41%），建议设置渠道留存门槛。")

        print(f"  [Mock LLM unknown] text")
        return MockResponse(content="完成。")


class MockResponse:
    def __init__(self, content=None, tool_calls=None):
        self.choices = [MockChoice(content, tool_calls)]


class MockChoice:
    def __init__(self, content, tool_calls):
        self._message = MockMessage(content, tool_calls)

    @property
    def message(self):
        return self._message


class MockMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        if tool_calls:
            self.tool_calls = []
            for tc in tool_calls:
                if isinstance(tc, MockToolCall):
                    self.tool_calls.append(MockTC(tc.name, tc.arguments))
                else:
                    self.tool_calls.append(MockTC(**tc))
        else:
            self.tool_calls = None

    def model_dump(self):
        d = {"role": "assistant"}
        if self.content:
            d["content"] = self.content
        elif self.tool_calls:
            d["tool_calls"] = [tc.model_dump() for tc in self.tool_calls]
        return d


class MockToolCall:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = json.dumps(arguments, ensure_ascii=False) if isinstance(arguments, dict) else arguments


class MockTC:
    def __init__(self, name, arguments):
        self.id = f"call_{name}_{int(time.time() * 1000)}"
        self.function = MockToolCall(name, arguments)

    def model_dump(self):
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.function.name,
                "arguments": self.function.arguments,
            },
        }


# ═══════════════════════════════════════════════════════════════
# 模拟版 run_manager_loop（支持 MockLLM）
# ═══════════════════════════════════════════════════════════════

async def run_manager_loop_mock(
    client,
    session_map: dict,
    all_mcp_tools: list[dict],
    user_input: str,
    memory: MemoryManager,
    system_prompt: str,
    max_turns: int = 8,
):
    """与 main_agent.run_manager_loop 相同逻辑，但兼容 MockLLM"""

    DELEGATE_TOOL_DEF = {
        "type": "function",
        "function": {
            "name": "delegate_sub_agent",
            "description": "委派复杂分析任务给子 Agent。agent_type: data_explorer/analyst/predictor/researcher。task: 具体任务描述。",
            "parameters": {
                "type": "object",
                "properties": {
                    "agent_type": {
                        "type": "string",
                        "enum": ["data_explorer", "analyst", "predictor", "researcher"],
                    },
                    "task": {"type": "string"},
                },
                "required": ["agent_type", "task"],
            },
        },
    }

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
                    result = await run_sub_agent(client, session_map, agent_type, task, all_mcp_tools)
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
            return content

    return None


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

DEMO_QUERY = "最近一周注册的新用户，次日留存率从 45% 掉到了 32%，帮我查原因并预测下周趋势"


async def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    exit_stack = AsyncExitStack()

    # 用 Mock LLM（不消耗 API）
    client = MockLLM()

    print("=" * 50)
    print("JKY Agent Demo — Mock LLM 模式")
    print("展示 Multi-Agent 并行委派 + 多 MCP 工具调用 + 记忆压缩")
    print("=" * 50)

    print("\n正在连接 MCP Server...")
    tool_session = await connect_mcp_server(exit_stack, os.path.join(base_dir, "mcp_servers/tool_server.py"))
    knowledge_session = await connect_mcp_server(exit_stack, os.path.join(base_dir, "mcp_servers/knowledge_server.py"))

    session_map = {}
    all_mcp_tools = []

    if tool_session:
        tools = await load_mcp_tools(tool_session)
        for t in tools:
            session_map[t["function"]["name"]] = tool_session
        all_mcp_tools.extend(tools)
        print(f"  tool_server: {len(tools)} 个工具")

    if knowledge_session:
        tools = await load_mcp_tools(knowledge_session)
        for t in tools:
            session_map[t["function"]["name"]] = knowledge_session
        all_mcp_tools.extend(tools)
        print(f"  knowledge_server: {len(tools)} 个工具")

    print(f"共 {len(all_mcp_tools)} 个 MCP 工具 + delegate_sub_agent")

    skill_content = ""
    skill_path = os.path.join(base_dir, "skills", "user-insight.md")
    if os.path.exists(skill_path):
        with open(skill_path, "r", encoding="utf-8") as f:
            skill_content = f.read()
        print(f"已加载 Skill ({len(skill_content)} 字符)")

    system_prompt = build_manager_system_prompt(skill_content)
    memory = MemoryManager(max_tokens=8000)

    print(f"\nDemo Query: {DEMO_QUERY}")
    print("=" * 50)

    await run_manager_loop_mock(client, session_map, all_mcp_tools, DEMO_QUERY, memory, system_prompt)

    print("\n" + "=" * 50)
    print("Demo 完成！架构展示点：")
    print("  ✓ Manager ReAct 循环（3 轮）")
    print("  ✓ 并行委派 3 个子 Agent（第 1 轮 asyncio.gather）")
    print("  ✓ 子 Agent 独立工具调用（data_explorer/analyst/researcher）")
    print("  ✓ 预测子 Agent（第 2 轮）")
    print("  ✓ 结构化报告输出（第 3 轮）")
    print("  ✓ 3 层记忆压缩就绪")
    print("=" * 50)

    await exit_stack.aclose()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())

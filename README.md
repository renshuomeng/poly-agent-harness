# poly-agent-harness

平时写代码和做实验时经常要同时用 GPT、Gemini 再配合 Pi / Paseo 跑多代理任务，手动切模型、查接口报错、统计每次调用的 token 和耗时很麻烦，就顺手把常用的调度逻辑抽出来做成了一个轻量 Python 工具包。

主要解决四件事：
1. **多模型路由与兜底**：统一封装 OpenAI 兼容接口和 Gemini 接口，遇到 429 / 超时 / 5xx 自动指数退避重试，失败切备用模型；
2. **MCP 工具与权限控制**：按 JSON-RPC 2.0 `tools/list` 和 `tools/call` 做了进程内工具注册，用 Pydantic 校验入参，写操作默认关闭，需要显式放行；
3. **SKILL.md 技能加载**：沿用常见的 YAML frontmatter + Markdown 正文格式，按关键词把对应技能说明注入上下文（仓库里附了两个自己常用的 `code-review-loop` 和 `paper-experiment-audit`）；
4. **并行分析 + 交叉审阅与 Trace 台账**：支持起多个角色并行跑任务，再让第二个模型当 Reviewer 挑刺，直到输出 `APPROVED` 或达到轮数上限，每一步的模型、延迟、Token 数和父子依赖都会落盘到 JSONL 并导出 Markdown 报告。

## 流程概览

```mermaid
flowchart LR
    Task[输入任务] --> MCP[MCP 工具调用]
    MCP --> Skill[匹配 SKILL.md]
    Skill --> W1[代码分析角色]
    Skill --> W2[实验/方案角色]
    W1 --> Draft[主模型起草]
    W2 --> Draft
    Draft --> Critic{交叉审阅模型}
    Critic -->|需要修改| Revise[修订]
    Revise --> Critic
    Critic -->|APPROVED / 达上限| Out[输出结果]
    Draft -.-> Ledger[(JSONL Trace)]
    Critic -.-> Ledger
    Ledger --> Report[Markdown 报告]
```

## 快速运行

环境需要 Python 3.11+。CLI 默认走本地 Mock 数据，不配 API Key 也能直接跑通全流程看效果：

```bash
pip install -e ".[test]"

# 跑一次完整的多角色并行 + 交叉审阅演示
python -m poly_agent_harness demo

# 只跑双模型 Review 循环（把 max-rounds 改成 1 可看到未通过时返回非 0 退出码）
python -m poly_agent_harness review --max-rounds 2

# 查看当前加载的技能及触发匹配结果
python -m poly_agent_harness skills "audit an experiment"

# 运行单元测试
pytest -v
```

运行 `demo` 后的终端摘要大概长这样，同时会在 `traces/` 目录生成 `events.jsonl` 和对应 run 的 `.md` 报告：

```text
| 5 | critic | mock-gpt | 0.163 | 150 | 8 | $0.000000 | revise | 4 |
| 6 | revise | mock-gemini | 0.273 | 179 | 22 | $0.000000 | submit for review | 4, 5 |
| 7 | critic | mock-gpt | 0.206 | 160 | 1 | $0.000000 | approved | 6 |

APPROVED after 2 review(s)
Events: traces\events.jsonl
```

## 接入真实模型 API

配置 `OPENAI_API_KEY`、`OPENAI_MODEL`、`GEMINI_API_KEY`、`GEMINI_MODEL` 环境变量后，直接用 Python 调用：

```python
import asyncio
import os

from poly_agent_harness.ledger import Ledger
from poly_agent_harness.orchestrator import Harness
from poly_agent_harness.providers import GeminiProvider, OpenAIProvider, Router

author = Router(
    GeminiProvider(os.environ["GEMINI_MODEL"]),
    OpenAIProvider(os.environ["OPENAI_MODEL"]),  # 备用兜底
    retries=2,
)
critic = Router(OpenAIProvider(os.environ["OPENAI_MODEL"]), retries=2)

ledger = Ledger("traces/live.jsonl")
result = asyncio.run(
    Harness(ledger).review(
        "Design a paired ablation script for the retrieval reranker.",
        author=author,
        critic=critic,
        roles={"code": critic, "research": author},
        max_rounds=3,
    )
)
print(result)
ledger.export(f"traces/{ledger.run_id}.md")
```

兼容 OpenAI Chat Completions 协议的中转或本地部署服务，传 `base_url` 即可。

## 目录结构

```text
src/poly_agent_harness/
├── providers.py       # OpenAI / Gemini / Mock 适配器与重试路由
├── mcp_adapter.py     # JSON-RPC 2.0 工具注册、Pydantic 参数校验与写权限控制
├── skill_registry.py  # SKILL.md 解析与触发匹配
├── orchestrator.py    # 并行 fan-out/fan-in 与交叉审阅循环
├── ledger.py          # JSONL 调用台账与 Markdown 导出
└── cli.py             # 命令行入口
skills/                # 示例 SKILL.md
tests/                 # 单元测试
```

## Docker

```bash
docker build -t poly-agent-harness .
docker run --rm -v "$(pwd)/traces:/work/traces" poly-agent-harness
```

License: [MIT](LICENSE)

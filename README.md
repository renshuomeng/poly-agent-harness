# poly-agent-harness

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![Offline demo](https://img.shields.io/badge/demo-offline-15803d)
[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Run code and research analysis in parallel, combine the findings into a draft,
and ask a second model to challenge it. Every review decision links back to
the draft and analysis that informed it.

**中文简介** · 多模型编程与科研编排工具。并行分析代码和实验方案，汇总后交叉审阅，逐步记录模型、耗时、用量与决策依据。离线演示无需 API 密钥。

## Quickstart

Use Python 3.11+ in a virtual environment. Install once, then run offline.
If Pydantic 2.7+, PyYAML 6 and pytest are already available, you can skip
installation when running from the checkout.

```sh
python -m pip install ".[test]"
python -m poly_agent_harness demo
python -m poly_agent_harness review --max-rounds 2
python -m poly_agent_harness skills "audit an experiment"
pytest -v
```

The CLI uses deterministic fixtures even when keys are present. Custom tasks
change the selected skills and prompts. Mock responses illustrate a fixed
experiment plan. Use the Python API below for task-specific model output.

### A demo run

The critic asks for a seed count and uncertainty estimate. The revision adds
both. Excerpt from the console on Windows:

```text
| 5 | critic | mock-gpt | 0.163 | 150 | 8 | $0.000000 | revise | 4 |
| 6 | revise | mock-gemini | 0.273 | 179 | 22 | $0.000000 | submit for review | 4, 5 |
| 7 | critic | mock-gpt | 0.206 | 160 | 1 | $0.000000 | approved | 6 |

**948 tokens · $0.000000 estimated**

APPROVED after 2 review(s)
Pin dependencies. Replay baseline and patch on the frozen split for seeds 1–10. Report paired accuracy deltas and a 95% bootstrap CI.
Events: traces\events.jsonl
Report: traces\80a8baf1d0304dacbaf2173ebd4a1f5d.md
```

Use `--out PATH` to change the report directory. Each run appends JSONL
events and writes a separate Markdown report. Run IDs, latency and parallel
completion order vary. Try `review --max-rounds 1` for an unapproved draft
and exit code 1. Only an exact `APPROVED` after trimming whitespace passes.

## Architecture

```mermaid
flowchart TD
    T[Task] --> M[MCP tools/call]
    M --> S[SKILL.md matches]
    S --> C[Code analyst]
    S --> R[Research analyst]
    C --> A[Author]
    R --> A
    A --> K{Critic}
    K -->|Corrections| V[Revise]
    V --> K
    K -->|Approved or limit| O[Outcome]
    M -.-> L[(JSONL ledger)]
    C -.-> L
    R -.-> L
    A -.-> L
    V -.-> L
    K -.-> L
    L --> D[Markdown report]
```

- **Orchestration** uses local Pi/Paseo-inspired roles and Python task groups.
  The `review` command skips the parallel analysts. A round is one critic call.
- **Tools** implement the in-process MCP `tools/list` and `tools/call` subset
  over JSON-RPC 2.0. The host registers trusted handlers and declares writes.
  Pydantic validates arguments before execution. Writes default to denied.
  Transport, process isolation and MCP session negotiation are outside this subset.
- **Skills** use YAML frontmatter with `name`, `description` and optional
  `metadata.triggers` (CSV or list). Matching uses case-insensitive whole
  phrases and defaults to the skill name. Load a trusted directory with
  `load_skills(path)`. Markdown instructions enter the prompt.
- **Accounting** records parent IDs, routing history, decisions and usage,
  omitting prompts and generated bodies. Mock counts use whitespace. Set
  `Ledger(path, rates={model_id: (input_rate, output_rate)})` in USD per
  million tokens. Missing rates yield an unknown total. Failed calls may
  incur charges that the provider did not report.

## Connect live models

Set `GEMINI_API_KEY`, `GEMINI_MODEL`, `OPENAI_API_KEY` and `OPENAI_MODEL`
in the environment. The following example sends the task and drafts to
external services and may incur charges.

```python
import asyncio
import os

from poly_agent_harness.ledger import Ledger
from poly_agent_harness.orchestrator import Harness
from poly_agent_harness.providers import GeminiProvider, OpenAIProvider, Router

author = Router(GeminiProvider(os.environ["GEMINI_MODEL"]))
critic = Router(OpenAIProvider(os.environ["OPENAI_MODEL"]))
ledger = Ledger("traces/live.jsonl")
result = asyncio.run(Harness(ledger).review(
    "Design a paired experiment for a retrieval ranking patch.",
    author, critic, roles={"code": critic, "research": author}, max_rounds=3,
))
print(result)
ledger.export(f"traces/{ledger.run_id}.md")
```

Use `Router(primary, backup, retries=2, backoff=0.5)` for automatic fallback.
Each provider gets up to two retries on transport errors, HTTP 408, 429 or
5xx. Exponential delays respect longer `Retry-After` values. Other provider
errors advance immediately. Only configure backups permitted to see the same
data. Use `complete(prompt)` in synchronous code and `await acomplete(prompt)`
inside an event loop. OpenAI-compatible services must support Chat Completions
with usage counts. Supply the API root via `base_url`.

## Project structure

```text
src/poly_agent_harness/
  providers.py       HTTP adapters, mock fixtures and routing
  mcp_adapter.py     tool schemas, dispatch and permissions
  skill_registry.py  frontmatter parsing and matching
  orchestrator.py    concurrent analysis and review
  ledger.py          event provenance and cost reports
  cli.py             offline commands
skills/              code review and experiment audit instructions
tests/               provider, tool, skill and workflow checks
.github/workflows/   Python 3.11 and 3.12 CI
```

## Docker

```sh
docker build -t poly-agent-harness .
docker run --rm poly-agent-harness
docker run --rm poly-agent-harness skills
```

The container runs as UID 10001. Mount a writable volume at `/work/traces`
to retain reports after exit.

[MIT License](LICENSE)

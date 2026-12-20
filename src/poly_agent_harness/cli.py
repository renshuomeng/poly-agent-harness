"""Offline demo and skill discovery."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, Field

from .ledger import Ledger
from .mcp_adapter import Registry
from .orchestrator import Harness
from .providers import MockProvider, Reply, Router
from .skill_registry import load_skills


class Query(BaseModel):
    task: str = Field(min_length=1)


def resolve(task, ledger):
    start = perf_counter()
    tools = Registry()
    tools.register("skills.match", Query, lambda q: {
        s.name: s.instructions for s in load_skills() if s.matches(q.task)
    })
    response = tools.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": "skills.match", "arguments": {"task": task}}})
    result = response["result"]
    if result["isError"]:
        raise RuntimeError("Skill lookup failed")
    matches = json.loads(result["content"][0]["text"])
    instructions = "\n".join(f"[{name}] {body}" for name, body in matches.items())
    event = ledger.record("skills.match", Reply("", "local", 0, 0),
                          (perf_counter() - start) * 1000, ", ".join(matches) or "no match")
    return task + "\n" + instructions, event


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="poly-agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("skills").add_argument("query", nargs="?")
    for name in ("demo", "review"):
        p = sub.add_parser(name)
        p.add_argument("task", nargs="?", default="Review the patch and plan a baseline experiment.")
        p.add_argument("--out", type=Path, default=Path("traces"))
        p.add_argument("--max-rounds", type=int, default=3)
    args = parser.parse_args(argv)
    if args.command == "skills":
        for skill in load_skills():
            if not args.query or skill.matches(args.query):
                print(f"{skill.name}  {skill.description}")
        return 0
    if args.max_rounds < 1 or not args.task.strip():
        parser.error("Provide a nonempty task and positive round limit")
    author = Router(MockProvider("mock-gemini"))
    critic = Router(MockProvider("mock-gpt"))
    roles = {"code": critic, "research": author} if args.command == "demo" else {}
    ledger = Ledger(args.out / "events.jsonl", {m: (0, 0) for m in ("local", author.model, critic.model)})
    task, event = resolve(args.task, ledger)
    outcome = asyncio.run(Harness(ledger).review(task, author, critic, roles=roles,
                                                parents=(event,), max_rounds=args.max_rounds))
    report = args.out / f"{ledger.run_id}.md"
    ledger.export(report)
    print(ledger.markdown())
    print("APPROVED" if outcome.approved else "UNAPPROVED", f"after {outcome.rounds} review(s)")
    print(outcome.draft)
    if not outcome.approved:
        print(outcome.feedback)
    print(f"Events: {ledger.path}\nReport: {report}")
    return 0 if outcome.approved else 1

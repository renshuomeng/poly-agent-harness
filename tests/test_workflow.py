import asyncio
import json
import subprocess
import sys

import pytest

from poly_agent_harness.ledger import Ledger
from poly_agent_harness.orchestrator import Harness
from poly_agent_harness.providers import MockProvider, Reply


def test_parallel_fan_in(tmp_path):
    seen, prompts = set(), []
    ready = asyncio.Event()

    class Peer(MockProvider):
        async def acomplete(self, prompt):
            seen.add(self.model)
            if len(seen) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), timeout=2)
            return self.complete(prompt)

    class Author(MockProvider):
        def complete(self, prompt):
            prompts.append(prompt)
            return super().complete(prompt)

    ledger = Ledger(tmp_path / "events")
    roles = {"a": Peer("one", "first note"), "b": Peer("two", "second note")}
    result = asyncio.run(Harness(ledger).review("task", Author(), MockProvider("critic"), roles=roles))
    assert result.approved and result.rounds == 2
    assert "first note" in prompts[0] and "second note" in prompts[0]
    assert "Specify the uncertainty" in prompts[1]
    assert sorted(ledger.rows[2]["parents"]) == [1, 2]
    assert ledger.rows[-1]["decision"] == "approved"


def test_never_approve_substring_or_unreviewed_revision(tmp_path):
    ledger = Ledger(tmp_path / "events")
    result = asyncio.run(Harness(ledger).review(
        "task", MockProvider(), MockProvider("critic", "NOT APPROVED"), max_rounds=2))
    assert not result.approved and result.rounds == 2
    assert [r["step"] for r in ledger.rows] == ["draft", "critic", "revise", "critic"]
    assert ledger.rows[-1]["decision"] == "limit reached"


def test_invalid_limit(tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(Harness(Ledger(tmp_path / "events")).review(
            "task", MockProvider(), MockProvider(), max_rounds=0))


def test_cost_and_append(tmp_path):
    path = tmp_path / "trace.jsonl"
    ledger = Ledger(path, {"paid": (2, 8)})
    ledger.record("draft", Reply("private", "paid", 1000, 250), 1.2, "send | review")
    ledger.export(tmp_path / "report.md")
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "1250 tokens" in report and "$0.004000" in report and r"send \| review" in report
    second = Ledger(path)
    second.record("critic", Reply("", "unknown", 1, 2), 2, "approved")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 and rows[0]["run_id"] != rows[1]["run_id"]
    assert rows[1]["cost_usd"] is None and "unknown estimated" in second.markdown()
    assert "private" not in str(rows)


@pytest.mark.parametrize("command,limit,status,count", [("demo", 3, 0, 7), ("review", 1, 1, 3)])
def test_cli(tmp_path, command, limit, status, count):
    proc = subprocess.run([sys.executable, "-m", "poly_agent_harness", command,
                           "--max-rounds", str(limit), "--out", str(tmp_path)],
                          capture_output=True, encoding="utf-8")
    assert proc.returncode == status, proc.stderr
    rows = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == count
    assert "paper-experiment-audit" in rows[0]
    report, = tmp_path.glob("*.md")
    assert report.read_text(encoding="utf-8").strip() in proc.stdout
    assert ("UNAPPROVED" in proc.stdout) == bool(status)

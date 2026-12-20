"""Append-only events and per-run Markdown reports."""
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .providers import Reply


class Ledger:
    def __init__(self, path, rates=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.rates = rates or {}  # USD per million input and output tokens
        self.run_id = uuid4().hex
        self.rows = []

    def record(self, step, reply: Reply, latency_ms, decision, *, parents=()):
        rates = self.rates.get(reply.model)
        cost = None if rates is None else (
            reply.input_tokens * rates[0] + reply.output_tokens * rates[1]
        ) / 1_000_000
        row = dict(run_id=self.run_id, timestamp=datetime.now(timezone.utc).isoformat(),
                   id=len(self.rows) + 1, parents=list(parents), step=step,
                   model=reply.model, latency_ms=round(latency_ms, 3),
                   input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                   cost_usd=cost, decision=decision, route=list(reply.route))
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        self.rows.append(row)
        return row["id"]

    def markdown(self):
        def money(cost):
            return "unknown" if cost is None else f"${cost:.6f}"

        def cell(value):
            return str(value).replace("|", "\\|").replace("\n", " ")

        lines = ["# Run " + self.run_id, "",
                 "| # | Step | Model | ms | In | Out | USD | Decision | Parents |",
                 "|---:|---|---|---:|---:|---:|---:|---|---|"]
        for r in self.rows:
            values = (r["id"], r["step"], r["model"], r["latency_ms"], r["input_tokens"],
                      r["output_tokens"], money(r["cost_usd"]), r["decision"],
                      ", ".join(map(str, r["parents"])) or "-")
            lines.append("| " + " | ".join(map(cell, values)) + " |")
        tokens = sum(r["input_tokens"] + r["output_tokens"] for r in self.rows)
        costs = [r["cost_usd"] for r in self.rows]
        total = None if None in costs else sum(costs)
        lines.extend(["", f"**{tokens} tokens · {money(total)} estimated**", ""])
        return "\n".join(lines)

    def export(self, path):
        Path(path).write_text(self.markdown(), encoding="utf-8")

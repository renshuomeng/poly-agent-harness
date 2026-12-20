"""Concurrent analysis followed by bounded, fail-closed review."""
import asyncio
from dataclasses import dataclass
from time import perf_counter

from .ledger import Ledger
from .providers import Provider, ProviderError, Reply


@dataclass(frozen=True)
class Outcome:
    draft: str
    approved: bool
    rounds: int
    feedback: str


class Harness:
    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    async def _step(self, role, model: Provider, context, parents, *, final=False):
        start = perf_counter()
        try:
            result = await model.acomplete(f"{role}\n{context}")
        except ProviderError as exc:
            self.ledger.record(role, Reply("", model.model, 0, 0),
                               (perf_counter() - start) * 1000, f"failed: {exc}", parents=parents)
            raise
        decision = "contribute"
        if role == "critic":
            if result.text.strip() == "APPROVED":
                decision = "approved"
            else:
                decision = "limit reached" if final else "revise"
        elif role in ("draft", "revise"):
            decision = "submit for review"
        event = self.ledger.record(role, result, (perf_counter() - start) * 1000,
                                   decision, parents=parents)
        return result.text, event

    async def fan_out(self, task, roles: dict[str, Provider], parents=()):
        async with asyncio.TaskGroup() as group:
            jobs = {role: group.create_task(self._step(role, model, task, parents))
                    for role, model in roles.items()}
        return {role: job.result() for role, job in jobs.items()}

    async def review(self, task, author: Provider, critic: Provider, *,
                     max_rounds=3, roles=None, parents=()):
        if max_rounds < 1:
            raise ValueError("max_rounds must be positive")
        notes = await self.fan_out(task, roles or {}, parents)
        brief = f"Write a concrete solution for this task:\n{task}"
        for role, (note, _) in notes.items():
            brief += f"\nAnalysis from {role}: {note}"
        sources = tuple(event for _, event in notes.values()) or parents
        draft, submission = await self._step("draft", author, brief, sources)
        for number in range(1, max_rounds + 1):
            check = (f"Find errors and missing evidence for task:\n{task}\n"
                     "Return exactly APPROVED if sound, otherwise give specific corrections."
                     f"\nDRAFT\n{draft}")
            feedback, review = await self._step("critic", critic, check, (submission,),
                                                final=number == max_rounds)
            approved = feedback.strip() == "APPROVED"
            if approved or number == max_rounds:
                return Outcome(draft, approved, number, feedback)
            revision = f"{brief}\nRevise this draft:\n{draft}\nAddress feedback:\n{feedback}"
            draft, submission = await self._step("revise", author, revision, (submission, review))

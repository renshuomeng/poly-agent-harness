"""Discover local skills without executing any skill code."""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    triggers: tuple[str, ...]
    instructions: str

    def matches(self, task):
        return any(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", task, re.I)
                   for word in self.triggers)


def _load(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    try:
        if not lines or lines[0].strip() != "---":
            raise ValueError
        end = lines.index("---", 1)
        meta = yaml.safe_load("\n".join(lines[1:end]))
        name, description = meta["name"], meta["description"]
        body = "\n".join(lines[end + 1:]).strip()
        extra = meta.get("metadata") or {}
        triggers = meta.get("triggers", extra.get("triggers", meta.get("keywords", [name])))
        if isinstance(triggers, str):
            triggers = [s.strip() for s in triggers.split(",")]
        if not isinstance(triggers, list) or not triggers or not all(
            isinstance(s, str) and s.strip() for s in (name, description, body, *triggers)
        ):
            raise ValueError
        return Skill(name, description.strip(), tuple(triggers), body)
    except (ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError) as exc:
        raise ValueError(f"Invalid skill: {path}") from exc


def load_skills(root=None):
    if root is None:
        root = Path(__file__).parent / "skills"
        if not root.exists():
            root = Path(__file__).resolve().parents[2] / "skills"
    skills = {}
    for path in sorted(Path(root).rglob("SKILL.md")):
        skill = _load(path)
        if skill.name in skills:
            raise ValueError(f"Duplicate skill: {skill.name}")
        skills[skill.name] = skill
    return list(skills.values())

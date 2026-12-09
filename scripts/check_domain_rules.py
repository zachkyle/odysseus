#!/usr/bin/env python3
"""Check that every skill referenced in the agent prompt exists on disk.

Single source of truth guard: the prompt rules point at skills by name.
If a skill is renamed or removed, the prompt would silently reference
nothing. This lint fails loudly instead.

    check_domain_rules.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from src.agent_loop import _AGENT_RULES, _DOMAIN_RULES, _API_AGENT_RULES  # noqa: E402

SKILLS_DIR = REPO / "data" / "skills"

# "see **email** skill" inside _DOMAIN_RULES
SEE_RE = re.compile(r"see \*\*([a-z0-9-]+)\*\*")
# "[SKILLS TO USE: ...]" is not in the prompt; the skills list line is:
# "Skills: email, calendar, documents, ..."
LIST_RE = re.compile(r"Skills:\s*([a-z0-9,\- ]+)\.")


def existing_skills() -> set[str]:
    return {p.parent.name for p in SKILLS_DIR.rglob("SKILL.md")}


def main() -> int:
    on_disk = existing_skills()
    referenced: dict[str, set[str]] = {}

    for source_name, text in (
        ("_AGENT_RULES", _AGENT_RULES),
        ("_API_AGENT_RULES", _API_AGENT_RULES),
    ):
        for match in LIST_RE.finditer(text):
            for name in match.group(1).split(","):
                referenced.setdefault(name.strip(), set()).add(source_name)

    for domain, text in _DOMAIN_RULES.items():
        for match in SEE_RE.finditer(text):
            referenced.setdefault(match.group(1), set()).add(f"_DOMAIN_RULES[{domain}]")

    missing = {name: where for name, where in referenced.items() if name not in on_disk}
    for name, where in sorted(missing.items()):
        print(f"MISSING skill '{name}' referenced by {', '.join(sorted(where))}")

    print(f"checked {len(referenced)} referenced skills against {len(on_disk)} on disk")
    if missing:
        print(f"FAIL: {len(missing)} missing skill(s)")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

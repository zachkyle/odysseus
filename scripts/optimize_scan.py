#!/usr/bin/env python3
"""
optimize_scan.py — read-only Optimize sweep of the local SkyNet/Odysseus ecosystem.

NON-DESTRUCTIVE: does NOT delete, move, modify, or reorganize anything. Produces a
JSON report. Reorganization/defragmentation requires explicit confirmation.

HONEST LIMITS:
- Scans ONLY the local host (authorized). Cannot scan machines that are not
  connected + authorized. SkyNet is multi-machine; disconnected/unpaired machines
  are NOT scanned. Kali Linux not connected yet.
- Cannot verify no knowledge gatekeeping, no structure conflicts, containerized
  per-account moat, or MCPFS name/origin.
- Cannot verify connections/latency to unreachable hosts; only checks local.
"""
import json
import os
import sys
from pathlib import Path
from collections import defaultdict

ROOT = Path(os.environ.get("ODYSSEUS_ROOT", "/home/opc/odysseus"))

EXCLUDE_DIRS = {"node_modules", ".git", "venv", "__pycache__", ".venv", "dist", "build", ".next"}
STALE_SUFFIXES = (".bak", "~", ".orig", ".old", ".tmp", ".rej", ".swp", ".save")
STALE_NAMES = {"core", "tmp", "tmp_pytest_probe"}

def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith(".git")]
        for fn in filenames:
            yield Path(dirpath) / fn

def scan():
    report = {
        "root": str(ROOT),
        "read_only": True,
        "destructive": False,
        "scan_scope": "local host only; cannot scan disconnected/unauthorized machines; Kali not connected; SkyNet multi-machine not fully scanned",
        "machine_limits": "machine.list only zachshpenvy offline/unpaired; no Kali; cannot scan unreachable",
        "counts": {},
        "stale_files": [],
        "duplicate_candidates": [],
        "corrupt_files": [],
        "structure": {},
        "not_checked": [
            "no knowledge gatekeeping verification across ALL systems",
            "no structure conflict verification",
            "no containerized per-account moat verification",
            "no MCPFS name/origin verification",
            "no disconnected machine scanning",
            "no latency measurement to unreachable hosts",
        ],
        "proposed_actions": [],
    }

    files = list(iter_files(ROOT))
    report["counts"]["files_scanned"] = len(files)

    # Stale candidates
    for p in files:
        name = p.name
        if any(name.endswith(suf) for suf in STALE_SUFFIXES) or name.startswith("core.") or name in STALE_NAMES or name.startswith(".bak"):
            report["stale_files"].append(str(p.relative_to(ROOT)))
        if ".bak" in name or name.endswith(".bak"):
            report["stale_files"].append(str(p.relative_to(ROOT)))

    report["stale_files"] = sorted(set(report["stale_files"]))[:500]

    # Duplicate candidates by name+size (not content hash; cheap)
    by_key = defaultdict(list)
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        by_key[(p.name, size)].append(str(p.relative_to(ROOT)))
    for key, paths in by_key.items():
        if len(paths) > 1:
            report["duplicate_candidates"].append({"name": key[0], "size": key[1], "paths": paths[:20]})
    report["duplicate_candidates"] = report["duplicate_candidates"][:200]

    # Corrupt JSON candidates (read-only check)
    for p in files:
        if p.suffix == ".json":
            try:
                with open(p, "r", encoding="utf-8") as f:
                    json.load(f)
            except Exception as e:
                report["corrupt_files"].append({"path": str(p.relative_to(ROOT)), "error": type(e).__name__ + ": " + str(e)[:120]})
    report["corrupt_files"] = report["corrupt_files"][:200]

    # Structure snapshot
    report["structure"] = {
        "top_level": sorted([p.name for p in ROOT.iterdir()])[:200],
        "mcp_servers_dir": sorted([p.name for p in (ROOT / "mcp_servers").iterdir()]) if (ROOT / "mcp_servers").exists() else [],
        "data_skills": sorted([p.name for p in (ROOT / "data" / "skills").iterdir()]) if (ROOT / "data" / "skills").exists() else [],
        "note": "folder organization snapshot; can't verify no conflict; can't verify MCPFS",
    }

    # Proposed actions (NOT applied)
    if report["stale_files"]:
        report["proposed_actions"].append("Review stale candidates; do NOT auto-delete; confirm before removing.")
    if report["duplicate_candidates"]:
        report["proposed_actions"].append("Review duplicate candidates; do NOT auto-move/delete; confirm before dedup.")
    if report["corrupt_files"]:
        report["proposed_actions"].append("Review corrupt JSON; repair carefully; backup first; confirm.")
    report["proposed_actions"].append("Defragment + organize in folders requires explicit confirmation; not auto-applied.")

    return report

if __name__ == "__main__":
    json.dump(scan(), sys.stdout, indent=2, default=str)

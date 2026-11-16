#!/usr/bin/env python3
"""CI change detection: does a pull request need the FreeCAD jobs?

    python3 tests/ci_scope.py BASE_SHA HEAD_SHA

Prints ``freecad=true`` or ``freecad=false`` (and appends it to $GITHUB_OUTPUT
when set). The diff is BASE...HEAD, i.e. everything the pull request changes
across all its commits, not just the latest push.

Only files that cannot change what FreeCAD executes may skip the FreeCAD jobs.
This is an allowlist on purpose: every other path, including new, renamed and
deleted ones, selects the full suite, so restructuring the repository can never
make tests silently disappear. The lint and pure-Python jobs always run; they
validate every JSON request shown in the docs and the release metadata.

A finer, per-operation selection is not worth its risk here: every operation
module imports the shared core (validation, catalog, document, geometry,
selectors), and the whole FreeCAD suite takes about two minutes.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
import sys
from typing import Iterable, List, Optional

# Whole-path patterns; "*" never crosses a folder ("*.md" is top level only).
NO_FREECAD = (
    "*.md",  # README, SKILL.md, CHANGELOG, skill-card: prose, requests checked by the pure tests
    "docs/*.md",  # the agent's reference; OPERATIONS.md is checked against the catalog
    "LICENSE",
    ".gitignore",
    ".clawhubignore",  # what ClawHub publishes
    "skill.json",  # release metadata, checked against SKILL.md by the pure tests
    ".claude-plugin/marketplace.json",
)


def skips_freecad(path: str) -> bool:
    path = path.replace("\\", "/")
    return any(fnmatch.fnmatchcase(path, pat) and path.count("/") == pat.count("/") for pat in NO_FREECAD)


def needs_freecad(paths: Iterable[str]) -> bool:
    paths = list(paths)
    # No list (diff failed, empty pull request): nothing proves FreeCAD is unaffected.
    return not paths or not all(skips_freecad(p) for p in paths)


def changed_files(base: str, head: str, cwd: Optional[str] = None) -> Optional[List[str]]:
    # --no-renames lists a moved file under both names, so moving code into docs/ still counts as code.
    cmd = ["git", "diff", "--name-only", "--no-renames", f"{base}...{head}"]
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"::warning::git diff failed ({e}); running the full suite", file=sys.stderr)
        return None
    return [line for line in out.splitlines() if line]


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    files = changed_files(*argv) or []
    freecad = needs_freecad(files)
    heavy = [f for f in files if not skips_freecad(f)]
    if not files:
        why = "no changed files could be listed"
    elif freecad:
        why = "changes outside docs/metadata: " + ", ".join(heavy[:10]) + (" ..." if len(heavy) > 10 else "")
    else:
        why = "only docs/metadata changed (lint and pure tests still run)"
    line = f"freecad={'true' if freecad else 'false'}"
    print(f"{line}  # {why}")
    for var, text in (("GITHUB_OUTPUT", line), ("GITHUB_STEP_SUMMARY", f"**FreeCAD jobs:** {line} ({why})")):
        if os.environ.get(var):
            with open(os.environ[var], "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

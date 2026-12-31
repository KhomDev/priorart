#!/usr/bin/env python3
"""Prepare an empty-submodule DEV codebase tree that reproduces weights/v1.json.

Why this script exists:
  1. eval/dupbench/clone_codebases.py checks out each pinned sponsor snapshot
     with `git checkout -f FETCH_HEAD` and does NOT run
     `git submodule update --init`. Every gitlink (mode 160000) therefore
     appears as an empty directory, which `git ls-files --deleted` treats as
     present while `priorart anchors index` indexes zero submodule files.
     Populating submodules changes the indexed symbol universe and shifts the
     ranker dataset; removing an empty gitlink directory causes
     `build_ranker_data.py` to skip the contest as `checkout-incomplete`.
  2. Out of the 89 reachable DEV (train + validation) codebases, exactly one
     contest — `2024-05-olas` — contains a Windows-reserved path component
     (`tokenomics/abis/aux/GovernorOLAS.json` and
     `tokenomics/abis/aux/Vault.json`; `aux` is a reserved DOS device name).
     When `weights/v1.json` was generated on Windows, `git checkout` failed on
     those tracked files, so `build_ranker_data.py` skipped `2024-05-olas` as
     `checkout-incomplete` (leaving 83 contests used: 37 train + 26 validation
     contributing pairs, plus 20 with 0 pairs). On POSIX hosts `git checkout`
     succeeds on `2024-05-olas`, shifting validation from 990/1,392 to 1,430.

This script builds a clean, local-only checkout tree under `--out` from
already-cloned repositories in `--source-dir` (no network access, never
touches `FINAL`), leaving every gitlink path as an empty directory and
(by default, `--match-windows-v1`) skipping any contest whose pinned tree
contains a Windows-invalid path so that running `build_ranker_data.py`,
`train_ranker.py`, and `calibrate_alarm.py` reproduces `weights/v1.json`
(train 631/1,163; validation 990/1,392) and `weights/alarm-v1.json` (tail
149/162) on both POSIX and Windows hosts.

Usage:
  python eval/dupbench/prepare_dev_repro_sources.py \
    --source-dir target/dupbench-sources \
    --out target/dupbench-sources-v1-repro
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

WIN_RESERVED_RE = re.compile(
    r"(^|/)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|/|$)", re.IGNORECASE
)
WIN_ILLEGAL_CHAR_RE = re.compile(r'[<>:"\\|?*]')


def git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.longpaths=true", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def windows_invalid_paths(repo_dir: Path, commit: str) -> list[str]:
    proc = git(["-C", str(repo_dir), "ls-tree", "-r", "--name-only", commit])
    if proc.returncode != 0:
        return []
    bad: list[str] = []
    for line in proc.stdout.splitlines():
        if WIN_RESERVED_RE.search(line) or WIN_ILLEGAL_CHAR_RE.search(line):
            bad.append(line)
    return bad


def gitlink_paths(repo_dir: Path, commit: str) -> list[str]:
    proc = git(["-C", str(repo_dir), "ls-tree", "-r", commit])
    if proc.returncode != 0:
        return []
    links: list[str] = []
    for line in proc.stdout.splitlines():
        # Format: "<mode> <type> <sha>	<path>"
        if line.startswith("160000 "):
            _, path = line.split("	", 1)
            links.append(path)
    return links


def prepare_one(src: Path, dst: Path, commit: str) -> str:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    proc = git(["init", "-q", str(dst)])
    if proc.returncode != 0:
        return f"init-failed:{(proc.stderr or proc.stdout).strip()[:160]}"
    alternates = dst / ".git" / "objects" / "info" / "alternates"
    alternates.parent.mkdir(parents=True, exist_ok=True)
    alternates.write_text(str((src / ".git" / "objects").resolve()) + "\n", encoding="utf-8")
    proc = git(["-C", str(dst), "checkout", "-f", "--detach", commit])
    if proc.returncode != 0:
        return f"checkout-failed:{(proc.stderr or proc.stdout).strip()[:160]}"
    for rel in gitlink_paths(dst, commit):
        sub_dir = dst / rel
        if sub_dir.exists() or sub_dir.is_symlink():
            if sub_dir.is_dir() and not sub_dir.is_symlink():
                shutil.rmtree(sub_dir)
            else:
                sub_dir.unlink()
        sub_dir.mkdir(parents=True, exist_ok=True)
    head = git(["-C", str(dst), "rev-parse", "HEAD"]).stdout.strip()
    if head.lower() != commit.lower():
        return f"head-mismatch:{head[:12]}"
    deleted = git(["-C", str(dst), "ls-files", "--deleted"]).stdout.strip()
    if deleted:
        return f"deleted-files:{len(deleted.splitlines())}"
    return "prepared"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        required=True,
        help="Directory containing already-cloned Dup-Bench DEV repositories (<source-dir>/<slug>)",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "target" / "dupbench-sources-v1-repro"),
        help="Output directory for empty-submodule DEV repro checkouts",
    )
    parser.add_argument("--codebases", default=str(HERE / "codebases.json"))
    parser.add_argument(
        "--include-windows-invalid",
        action="store_true",
        help="Do not skip contests with Windows-invalid tracked paths (will NOT reproduce v1.json)",
    )
    args = parser.parse_args(argv[1:])

    src_root = Path(args.source_dir).resolve()
    out_root = Path(args.out).resolve()
    if src_root == out_root:
        raise SystemExit("--out must be different from --source-dir")

    codebases = json.loads(Path(args.codebases).read_text(encoding="utf-8"))["codebases"]
    prepared: list[str] = []
    skipped_missing: list[str] = []
    skipped_windows_invalid: dict[str, list[str]] = {}
    errors: dict[str, str] = {}

    for slug, entry in sorted(codebases.items()):
        split = entry.get("split")
        if split not in ("train", "validation"):
            continue
        if entry.get("status") != "repo+commit":
            skipped_missing.append(slug)
            continue
        src = src_root / slug
        if not src.is_dir():
            errors[slug] = "source-missing"
            continue
        commit = entry["commit"]
        bad = windows_invalid_paths(src, commit)
        if bad and not args.include_windows_invalid:
            skipped_windows_invalid[slug] = bad
            continue
        status = prepare_one(src, out_root / slug, commit)
        if status == "prepared":
            prepared.append(slug)
        else:
            errors[slug] = status

    summary = {
        "source_dir": str(src_root),
        "out": str(out_root),
        "prepared": len(prepared),
        "skipped_pinned_missing": skipped_missing,
        "skipped_windows_invalid": skipped_windows_invalid,
        "errors": errors,
    }
    print(json.dumps(summary, indent=1))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

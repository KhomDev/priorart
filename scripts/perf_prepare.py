#!/usr/bin/env python3
"""P3 M2 helper: write the benchmark program folders that eval/benchmark/run.py
builds (dossier-a and dossier-b of every corpus whose cache is present) and
print the path of the largest one by total input bytes.

    python scripts/perf_prepare.py

Needs the gitignored cache from eval/benchmark/fetch.py. Writes only under
eval/cache/. Exit 2 if no corpus cache is present.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval" / "benchmark"))
import run  # noqa: E402  (eval/benchmark/run.py)
import yaml  # noqa: E402


def total_bytes(d: Path) -> int:
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file())


def main() -> int:
    found: list[tuple[int, str]] = []
    bench = ROOT / "eval" / "benchmark"
    for corpus in [bench] + sorted(p for p in bench.iterdir() if (p / "sources.yaml").is_file()):
        run.set_corpus(str(corpus))
        if not run.MANIFEST.is_file() or not run.CACHE.is_dir():
            continue
        manifest = yaml.safe_load(run.MANIFEST.read_text(encoding="utf-8"))
        try:
            dirs = [run.write_dossier_a(manifest), run.write_dossier_b(manifest)]
        except FileNotFoundError as e:
            print(f"skip {corpus.name}: {e}", file=sys.stderr)
            continue
        for d in dirs:
            found.append((total_bytes(d), str(d)))
            print(f"{total_bytes(d)}\t{d.relative_to(ROOT)}", file=sys.stderr)
    if not found:
        print("no benchmark cache: run eval/benchmark/fetch.py first", file=sys.stderr)
        return 2
    print(max(found)[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

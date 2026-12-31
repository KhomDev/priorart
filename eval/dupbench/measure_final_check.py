#!/usr/bin/env python3
"""One-shot FINAL measurement of `priorart check` on Dup-Bench FINAL.

Reads ONLY the `FINAL` split of `eval/dupbench/manifest.json` and
`eval/dupbench/labels.json`, plus the cached issue pages under
`--labels-dir/<slug>/page-*.json`. Never modifies the repository.

Protocol (pre-registered in eval/rounds/ROUND4_PREREG.md):
  - Duplicate recall@5: for each FINAL contest, build one dossier containing
    all paid-unique primaries with non-empty text (one markdown file per
    primary, `audits/issue-<N>.md`, headed `## [[issue-<N>]] <title>`), then
    run `priorart check <dup_file> --dossier <contest_dossier> --top-k 5
    --min-shared <N> --json` for each judged duplicate. A hit is counted iff
    any of the top-5 returned `prior_art` items matches `issue-<primary>`.
  - False-alarm rate (FAR) on paid-unique primaries: because Dup-Bench FINAL
    contests do not carry a separate prior-audit report per contest, each
    paid-unique primary `p` is queried with `priorart check` (`--top-k 5
    --min-shared <N> --json`) against a leave-one-out dossier containing all
    other paid-unique primaries `P \ {p}` of the same contest (same unit and
    non-duplicate definition as `build_ranker_data.py` and `pairs_run.py`).
    Any non-empty `prior_art` list is a false alarm. If `|P| <= 1`, the
    leave-one-out dossier has 0 prior items and produces 0 alarms.

Usage:
  python eval/dupbench/measure_final_check.py \
    --bin target/release/priorart \
    --min-shared 2 \
    --labels-dir .corpus/dupbench/labels \
    --out /path/to/final_min_shared_2.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
Z95 = 1.959964
TOP_K = 5


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson95(k: int, n: int) -> dict[str, float | None]:
    if n <= 0:
        return {"rate": None, "lo": None, "hi": None, "half_width": None}
    p = k / n
    z2 = Z95 * Z95
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (Z95 * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    lo = max(0.0, center - margin)
    hi = min(1.0, center + margin)
    return {
        "rate": round(p, 6),
        "lo": round(lo, 6),
        "hi": round(hi, 6),
        "half_width": round((hi - lo) / 2.0, 6),
    }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_issue_pages(labels_dir: Path, slug: str) -> dict[int, dict]:
    issues: dict[int, dict] = {}
    for page in sorted((labels_dir / slug).glob("page-*.json")):
        for item in load_json(page):
            number = item.get("number")
            if isinstance(number, int):
                issues[number] = item
    return issues


def issue_text(issue: dict | None) -> tuple[str, str] | None:
    if not issue:
        return None
    body = issue.get("body") or ""
    title = issue.get("title") or ""
    if not body.strip() and not title.strip():
        return None
    return title, body


def run_cmd(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def git_rev() -> str:
    proc = run_cmd(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def write_program_dir(dest: Path, slug: str, items: list[tuple[str, str, str]]) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    audits = dest / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    for number, title, body in items:
        head = f"## [[issue-{number}]] {title}\n\n"
        (audits / f"issue-{number}.md").write_text(
            head + body + "\n", encoding="utf-8", newline="\n"
        )
    (dest / "program.yaml").write_text(
        f"name: {slug}-judged\nplatform: code4rena\nknown_issues: none\n",
        encoding="utf-8",
        newline="\n",
    )
    (dest / "known-issues.md").write_text(
        "# Known issues\n\nnone\n", encoding="utf-8", newline="\n"
    )


def build_dossier(binary: Path, prog_dir: Path, out_dossier: Path) -> None:
    if out_dossier.exists():
        out_dossier.unlink()
    proc = run_cmd([str(binary), "build", str(prog_dir), "--out", str(out_dossier), "--json"])
    if proc.returncode != 0 or not out_dossier.is_file():
        raise RuntimeError(f"priorart build failed ({proc.returncode}): {proc.stderr[:400]}")


def check_one(binary: Path, finding_path: Path, dossier: Path, min_shared: int) -> dict:
    proc = run_cmd(
        [
            str(binary),
            "check",
            str(finding_path),
            "--dossier",
            str(dossier),
            "--top-k",
            str(TOP_K),
            "--min-shared",
            str(min_shared),
            "--json",
        ]
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"exit {proc.returncode}: {(proc.stderr or '').strip()[:300]}")
    return json.loads(proc.stdout)


def prior_text(item: dict) -> str:
    return " ".join(
        str(item.get(k) or "")
        for k in ("item_id", "id", "source_id", "source_title", "title", "section", "quote", "text")
    )


def matches_primary(primary: str, item: dict) -> bool:
    locator = f"issue-{primary}".lower()
    text = prior_text(item).replace(":", "-").lower()
    return locator in text


def summarize_rates(fa: int, nondup: int, hits: int, dup: int) -> dict:
    return {
        "false_alarm_rate": {"alarms": fa, "n": nondup, **wilson95(fa, nondup)},
        "duplicate_recall_at_5": {"hits": hits, "n": dup, **wilson95(hits, dup)},
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bin", required=True, help="Path to frozen priorart release binary")
    ap.add_argument("--min-shared", type=int, required=True, help="Minimum shared identifiers (>= 2)")
    ap.add_argument("--labels-dir", default=str(ROOT / ".corpus" / "dupbench" / "labels"))
    ap.add_argument("--manifest", default=str(HERE / "manifest.json"))
    ap.add_argument("--labels", default=str(HERE / "labels.json"))
    ap.add_argument("--out", required=True, help="Path to write raw JSON output")
    args = ap.parse_args(argv[1:])

    if args.min_shared < 2:
        raise SystemExit("--min-shared must be >= 2")

    binary = Path(args.bin).resolve()
    labels_dir = Path(args.labels_dir).resolve()
    manifest_path = Path(args.manifest).resolve()
    labels_path = Path(args.labels).resolve()
    out_path = Path(args.out).resolve()

    manifest = load_json(manifest_path)
    labels_all = load_json(labels_path)["contests"]
    ver_proc = run_cmd([str(binary), "--version"])
    version = ver_proc.stdout.strip()

    final_contests = [
        c for c in manifest["contests"] if str(c.get("split", "")).upper() == "FINAL"
    ]
    if not final_contests:
        raise SystemExit("No FINAL contests found in manifest")

    per_contest: dict[str, dict] = {}
    per_query: list[dict] = []
    errors: list[dict] = []
    skips: list[dict] = []

    tot_fa = tot_nondup = tot_hits = tot_dup = 0
    c4_fa = c4_nondup = c4_hits = c4_dup = 0
    sh_fa = sh_nondup = sh_hits = sh_dup = 0

    with tempfile.TemporaryDirectory(prefix="priorart-final-") as td:
        tmp = Path(td)
        for c in final_contests:
            slug = c["slug"]
            platform = c.get("platform", "code4rena").lower()
            issues = load_issue_pages(labels_dir, slug)
            clab = labels_all[slug]
            primaries = sorted((str(n) for n in clab.get("primaries", [])), key=int)
            duplicates = clab.get("duplicates", {})

            primary_items: list[tuple[str, str, str]] = []
            primary_map: dict[str, tuple[str, str]] = {}
            for num in primaries:
                parsed = issue_text(issues.get(int(num)))
                if parsed is None:
                    skips.append({"contest": slug, "role": "primary", "issue": num, "reason": "text-missing"})
                    continue
                primary_items.append((num, parsed[0], parsed[1]))
                primary_map[num] = parsed

            c_fa = c_nondup = c_hits = c_dup = 0
            c_dir = tmp / slug
            q_dir = c_dir / "queries"
            q_dir.mkdir(parents=True, exist_ok=True)

            # 1. Duplicate recall@5 against full contest primaries dossier
            if primary_items:
                full_prog = c_dir / "dossier-full-src"
                full_dossier = c_dir / "dossier-full.dossier"
                write_program_dir(full_prog, slug, primary_items)
                build_dossier(binary, full_prog, full_dossier)
            else:
                full_dossier = None

            for primary in sorted(duplicates, key=int):
                if primary not in primary_map or full_dossier is None:
                    for dup in sorted(duplicates[primary], key=int):
                        skips.append({"contest": slug, "role": "duplicate", "issue": str(dup), "expected": primary, "reason": "primary-missing"})
                    continue
                for dup in sorted(duplicates[primary], key=int):
                    parsed = issue_text(issues.get(int(dup)))
                    if parsed is None:
                        skips.append({"contest": slug, "role": "duplicate", "issue": str(dup), "expected": primary, "reason": "text-missing"})
                        continue
                    q_file = q_dir / f"dup-{dup}.md"
                    q_file.write_text(f"# {parsed[0]}\n\n{parsed[1]}\n", encoding="utf-8", newline="\n")
                    try:
                        rep = check_one(binary, q_file, full_dossier, args.min_shared)
                    except Exception as exc:
                        errors.append({"contest": slug, "role": "duplicate", "issue": str(dup), "error": str(exc)})
                        continue
                    got = rep.get("prior_art", [])[:TOP_K]
                    hit = any(matches_primary(primary, item) for item in got)
                    c_dup += 1
                    c_hits += int(hit)
                    per_query.append({
                        "contest": slug,
                        "platform": platform,
                        "measure": "duplicate_recall_at_5",
                        "issue": str(dup),
                        "expected": f"issue-{primary}",
                        "hit": hit,
                        "returned": [i.get("item_id") for i in got],
                    })

            # 2. Leave-one-out FAR on paid-unique primaries
            for num, title, body in primary_items:
                others = [it for it in primary_items if it[0] != num]
                if not others:
                    c_nondup += 1
                    per_query.append({
                        "contest": slug,
                        "platform": platform,
                        "measure": "false_alarm_rate",
                        "issue": num,
                        "alarm": False,
                        "returned": [],
                        "note": "single-primary-contest",
                    })
                    continue
                loo_prog = c_dir / f"loo-{num}-src"
                loo_dossier = c_dir / f"loo-{num}.dossier"
                write_program_dir(loo_prog, slug, others)
                build_dossier(binary, loo_prog, loo_dossier)
                q_file = q_dir / f"primary-{num}.md"
                q_file.write_text(f"# {title}\n\n{body}\n", encoding="utf-8", newline="\n")
                try:
                    rep = check_one(binary, q_file, loo_dossier, args.min_shared)
                except Exception as exc:
                    errors.append({"contest": slug, "role": "primary", "issue": num, "error": str(exc)})
                    continue
                got = rep.get("prior_art", [])[:TOP_K]
                alarm = len(got) > 0
                c_nondup += 1
                c_fa += int(alarm)
                per_query.append({
                    "contest": slug,
                    "platform": platform,
                    "measure": "false_alarm_rate",
                    "issue": num,
                    "alarm": alarm,
                    "returned": [i.get("item_id") for i in got],
                })
                shutil.rmtree(loo_prog, ignore_errors=True)
                loo_dossier.unlink(missing_ok=True)

            per_contest[slug] = {
                "platform": platform,
                "primaries_in_corpus": len(primary_items),
                **summarize_rates(c_fa, c_nondup, c_hits, c_dup),
            }
            tot_fa += c_fa; tot_nondup += c_nondup; tot_hits += c_hits; tot_dup += c_dup
            if platform == "sherlock":
                sh_fa += c_fa; sh_nondup += c_nondup; sh_hits += c_hits; sh_dup += c_dup
            else:
                c4_fa += c_fa; c4_nondup += c_nondup; c4_hits += c_hits; c4_dup += c_dup
            print(
                f"FINAL {slug} ({platform}): FAR {c_fa}/{c_nondup}, recall@5 {c_hits}/{c_dup}",
                file=sys.stderr,
                flush=True,
            )

    doc = {
        "schema": "priorart.dupbench.final-check/v1",
        "generated_by": "eval/dupbench/measure_final_check.py",
        "split": "FINAL",
        "min_shared": args.min_shared,
        "top_k": TOP_K,
        "provenance": {
            "tool_version": version,
            "binary_sha256": sha256_file(binary),
            "source_commit": git_rev(),
            "harness_sha256": sha256_file(Path(__file__).resolve()),
            "manifest_sha256": sha256_file(manifest_path),
            "labels_sha256": sha256_file(labels_path),
        },
        "contests_measured": len(per_contest),
        "tool_errors": errors,
        "skips": skips,
        "pooled": summarize_rates(tot_fa, tot_nondup, tot_hits, tot_dup),
        "by_platform": {
            "code4rena": summarize_rates(c4_fa, c4_nondup, c4_hits, c4_dup),
            "sherlock": summarize_rates(sh_fa, sh_nondup, sh_hits, sh_dup),
        },
        "per_contest": per_contest,
        "per_query": per_query,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "min_shared": args.min_shared,
        "contests_measured": doc["contests_measured"],
        "tool_errors": len(errors),
        "skips": len(skips),
        "pooled": doc["pooled"],
        "by_platform": doc["by_platform"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

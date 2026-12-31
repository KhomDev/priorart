# Round 4 pre-registration: one-shot Dup-Bench FINAL evaluation of `min_shared = 4`

Committed before fetching, opening, or reading any Dup-Bench FINAL data, labels,
or manifest contents beyond naming the `FINAL` split. Nothing in this file is a
measurement result.

## 1. Frozen binary, commit, and authority

- Owner approval (2026-12-31 11:33 CET):
  - Default `min_shared` **stays 2**.
  - Round 4 on Dup-Bench FINAL is approved, **one shot**.
  - The candidate **cannot ship as the default** from this run alone (any
    change to the default requires separate owner approval).
- Branch: `r4/final` created from `65d7f453cef55ec4e5dd0e5969dc37dcce1aa61e`
  (separate worktree; `r3/round3` and `r2/round2` untouched).
- Frozen release binary (`cargo build --release --locked`, `priorart 0.2.5`):
  - Source commit: `65d7f453cef55ec4e5dd0e5969dc37dcce1aa61e`
  - Binary `sha256`: `ee7b2291c79a2dafb38da189233909595fc56f9dfcf8b0eb1b1b34b420f3625a`
- Thresholds evaluated:
  - **Baseline:** `min_shared = 2` (shipped default)
  - **Candidate:** `min_shared = 4`

## 2. P3 §4 decision rule (verbatim)

Copied verbatim from `eval/P3_PREREGISTRATION.md:103-117`:

```markdown
## 4. Phase C decision rule (fixed now, before any held-out unit is read)

The duplicate warning is turned on only if **all** hold, on the sealed
held-out half, binary frozen before opening, run once:

1. held-out FAR's Wilson 95% upper bound < 30%;
2. held-out duplicate recall@5 of the candidate rule is not lower than the
   current binary's on the same units by more than the current binary's
   Wilson half-width;
3. the held-out half meets >= 60 judged paid+unique findings and >= 100
   duplicates; if it does not, the result is reported as descriptive and the
   warning stays off;
4. the maintainer approves the matcher PR.

Otherwise the warning stays off and the rejection is reported with numbers.
```

### Exact operational definitions for this run

- **Criterion 1 (FAR upper bound):** `wilson95_upper(fa_cand, n_paid_unique) < 0.30`
  (`Z = 1.959964`), evaluated on `min_shared = 4` on Dup-Bench FINAL.
- **Criterion 2 ("current" binary recall@5):** per §4 item 2 ("the current
  binary's on the same units"), "current" means the `min_shared = 2` baseline
  measured on Dup-Bench FINAL in this same run. Require:
  `recall_at_5(min_shared=4) >= recall_at_5(min_shared=2) - wilson95_half_width(hits_base, n_dup)`,
  where `wilson95_half_width = (upper95 - lower95) / 2` with `Z = 1.959964`.
- **Criterion 3 (minimum sample size):** `n_paid_unique >= 60` and `n_dup >= 100`
  scored queries on Dup-Bench FINAL.
- **Criterion 4 (maintainer approval):** owner step **outside this run**; even
  if criteria 1–3 pass, the candidate cannot ship as the default from this run
  alone.

## 3. Platform reporting and protocol note

- **Platform stratification:** Code4rena and Sherlock are reported separately
  with Wilson 95% intervals alongside the pooled figures, for both
  `min_shared = 2` and `min_shared = 4`. Per `eval/dupbench/README.md`,
  Dup-Bench FINAL consists of 17 Code4rena contests and 0 Sherlock contests;
  Sherlock is therefore reported as `n = 0` (N/A) rather than omitted.
- **FAR protocol note:** unlike the six corpora under `eval/benchmark/`,
  Dup-Bench FINAL contests do not carry a separate prior-audit report
  (`dossier-a`). In `eval/dupbench/measure_final_check.py`, FAR on paid-unique
  primaries is measured leave-one-out within each contest (each paid-unique
  primary `p` queried against a dossier of all other paid-unique primaries
  `P \ {p}`, matching the non-duplicate unit used by `build_ranker_data.py`
  and `pairs_run.py`). Duplicate recall@5 queries each judged duplicate against
  the contest's full primaries dossier (`dossier-b` equivalent).

## 4. Exact FINAL commands (committed harness)

No committed FINAL `priorart check` command existed before this preregistration;
`eval/dupbench/measure_final_check.py` is committed alongside this file before
any FINAL data is opened.

Integrity checks (offline, after FINAL cache is present):
```bash
python eval/dupbench/fetch.py --check
python eval/dupbench/build_manifest.py --check
```

One-shot FINAL measurement (exact same frozen binary, run once per threshold):
```bash
python eval/dupbench/measure_final_check.py \
  --bin target/release/priorart \
  --min-shared 2 \
  --labels-dir .corpus/dupbench/labels \
  --out target/final-check/min_shared_2.json

python eval/dupbench/measure_final_check.py \
  --bin target/release/priorart \
  --min-shared 4 \
  --labels-dir .corpus/dupbench/labels \
  --out target/final-check/min_shared_4.json
```

## 5. One-shot rule

- Dup-Bench FINAL is run **exactly once** at `min_shared = 2` and
  `min_shared = 4`.
- **No reruns after seeing results and no tuning.**
- A technical crash before any scores are produced allows a harness-only fix
  and a rerun, recorded explicitly in the gate packet.
- Once scored, Dup-Bench FINAL is permanently **SPENT** and recorded as spent
  in `eval/benchmark/BENCHMARK.md` and `docs/limitations.md`.

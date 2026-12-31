# Round 3 pre-registration: threshold sweep, leave-one-corpus-out validation, DEV repro, and robustness

Committed before running any Round 3 measurement. Nothing in this file is a
measurement result.

## 1. Base commit, binary, and data roles

- Base commit: `7c5f0c9f34a6e169eb809bb570ce400da90b7204` (current `r2/round2`
  tip).
- Reason for choosing `7c5f0c9`: it is the commit going to GitHub from Round 2,
  and before branching `r3/round3` I verified it is formatting-only relative to
  `1e2fccd`:
  - `git diff -w --stat 1e2fccd 7c5f0c9` touches only 4 test blocks
    (`src/dossier/import.rs`, `src/gates/mod.rs`, `src/match/mod.rs`,
    `tests/cli.rs`).
  - A token-level check stripping whitespace confirmed exact equality on
    `src/gates/mod.rs`, `src/match/mod.rs`, and `tests/cli.rs`, and only
    line-wrapping plus trailing commas on multi-line `Line { ... }` struct
    literals in `src/dossier/import.rs`. Zero semantic changes.
- Rebuilt release binary (`cargo build --release --locked`, `priorart 0.2.5`):
  - `sha256`: `ee7b2291c79a2dafb38da189233909595fc56f9dfcf8b0eb1b1b34b420f3625a`
- Baseline confirmation (must pass before proceeding with the sweep):
  - `PRIORART_CHECK_MIN_SHARED=2 bash eval/benchmark/measure_p1c.sh target/release/priorart`
    must reproduce pooled false alarms `45/144` and pooled duplicate recall@5
    `255/696`.
- Data roles:
  - All six corpora under `eval/benchmark/` (Tapioca [Sherlock],
    PoolTogether [Sherlock], Maia [Code4rena], Panoptic [Code4rena],
    Party [Code4rena], Wildcat [Code4rena]) are **IN-SAMPLE (DEV)**.
  - Dup-Bench FINAL is **not** opened or run in Round 3.

## 2. Step 1: Threshold sweep (IN-SAMPLE)

Exact command, run for each `N` in `{2, 3, 4, 5, 6}` using the rebuilt binary
above:

```bash
PRIORART_CHECK_MIN_SHARED=N bash eval/benchmark/measure_p1c.sh target/release/priorart
```

For every `N` in `{2, 3, 4, 5, 6}`, report false-alarm rate (FAR) and duplicate
recall@5 with Wilson 95% confidence intervals (`Z = 1.959964`):
- per corpus (all 6),
- pooled (all 6 corpora: 144 non-dup queries, 696 dup queries),
- pooled Code4rena (4 corpora: 44 non-dup queries, 547 dup queries),
- pooled Sherlock (2 corpora: 100 non-dup queries, 149 dup queries).

All Step 1 numbers are labelled **IN-SAMPLE**.

## 3. Step 2: Leave-one-corpus-out validation (6 folds)

Each corpus is scored independently by `measure_p1c.sh` (no cross-corpus state),
so each fold uses the per-corpus counts measured in Step 1.

For each fold `i` in `1..6`, hold out corpus `c_i` and define the 5-corpus
training set `T_i = C \ {c_i}`.

### Per-fold selection rule on `T_i`

Evaluate every candidate `N` in `{2, 3, 4, 5, 6}` against the Round 2 DEV gate
computed strictly on `T_i`:

1. **Pooled FAR on `T_i` below 25%:**
   `sum_{c in T_i} fa(c, N) / sum_{c in T_i} nondup_n(c) < 0.25`.
2. **Code4rena FAR on remaining Code4rena corpora in `T_i` below 35%:**
   `sum_{c in T_i and c in C4} fa(c, N) / sum_{c in T_i and c in C4} nondup_n(c) < 0.35`.
   (On these 6 corpora, 3 or 4 Code4rena corpora always remain in `T_i`; if a
   general fold ever had 0 Code4rena corpora remaining, this condition would be
   vacuous / N/A.)
3. **Pooled duplicate recall@5 on `T_i` within baseline Wilson 95% half-width:**
   Let `p0 = base_hits(T_i) / dup_n(T_i)` be the `N = 2` pooled duplicate
   recall@5 on `T_i`, and `hw0 = (upper95(base_hits(T_i), dup_n(T_i)) - lower95(base_hits(T_i), dup_n(T_i))) / 2`
   with `Z = 1.959964`. Require:
   `sum_{c in T_i} hits(c, N) / dup_n(T_i) >= p0 - hw0`.
4. **No single corpus in `T_i` loses more than 10 percentage points of duplicate recall@5 vs `N = 2`:**
   For every `c in T_i`:
   `hits(c, N) / dup_n(c) >= hits(c, 2) / dup_n(c) - 0.10`.

### Tie-break and fallback

- **Primary tie-break:** among all `N in {2, 3, 4, 5, 6}` passing conditions
  1–4 on `T_i`, select the `N` with the **highest pooled duplicate recall@5 on
  `T_i`**.
- **Secondary tie-break** (if tied on pooled duplicate recall@5 on `T_i`):
  lowest pooled FAR on `T_i`, then smallest `N`.
- **Fallback** (if no `N in {2, 3, 4, 5, 6}` passes conditions 1–4 on `T_i`):
  fall back to baseline `N = 2`. A fallback to `2` does **not** count as
  picking `3`, `4`, or `5`.

### Held-out evaluation and PASS/FAIL rule

For each fold `i`, take the selected `N_i` and read its false alarms and
duplicate recall@5 hits on the held-out corpus `c_i`. Pool the 6 held-out
folds (`144` non-dup queries and `696` dup queries total).

**PASS** if and only if **all three** hold:
1. Held-out folds pooled FAR is strictly below 25%:
   `sum_i fa(c_i, N_i) / 144 < 0.25` (i.e., `<= 35/144 = 24.31%`).
2. Held-out folds pooled duplicate recall@5 is within the Wilson 95% half-width
   of baseline (`N = 2`) on those same 6 folds:
   `sum_i hits(c_i, N_i) / 696 >= 255/696 - 0.0357044 = 0.330675`
   (i.e., `>= 231/696 = 33.19%`).
3. A threshold in `{3, 4, 5}` is selected in at least 5 of the 6 folds.

Otherwise **FAIL**: the rule is fitted and Dup-Bench FINAL stays sealed.

## 4. Step 3 and Step 4 acceptance criteria

- **Step 3 (DEV repro):** explain why `2024-05-olas` was excluded in the
  committed DEV run; commit a script under `eval/dupbench/` and documentation
  that sets up the empty-submodule checkout state so running the committed
  script plus the committed `build_ranker_data.py`, `train_ranker.py`, and
  `calibrate_alarm.py` commands reproduces exactly `train 631/1,163` and
  `validation 990/1,392`; document the truncated pins (`2023-12-autonolas`
  100/460, `2023-10-brahma` 400/481) without repinning. PASS only if the
  committed script + committed commands actually produce `631/1,163` and
  `990/1,392`.
- **Step 4 (Mutants + Fuzz):** run `cargo mutants` on the `--min-shared` path
  and code changed since `ad99b93`, killing every survivor with tests or
  excluding with a written reason (0 unexplained); run
  `bash scripts/fuzz_budget.sh 600` and report targets, runs, exec/s, corpus
  growth, crashes, and OOMs.

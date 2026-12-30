# Round 2 pre-registration: one DEV alarm candidate for `priorart check`

Committed before implementing or measuring the candidate. Only the existing
Round 1 A1 single-reader `ai` labels (`eval/benchmark/a1_labels_ai.json`,
commit `1871684`) and the existing A2 design artifacts
(`eval/benchmark/FALSE_ALARM_TAXONOMY.md`, `eval/benchmark/a2_predict.py`,
`eval/benchmark/fa_features.json`) were used to choose this candidate.
Nothing in this file is a measurement result.

## 1. Starting point and data roles

- Base commit: `ad99b93c99c6b2652e1536bad6559d107f09a7e9` (local `r1/round1`;
  matcher unchanged from `main` `0a588cffdc82959bccc871af66c3ab7685a0c641`).
- Baseline six-corpus IN-SAMPLE results:
  - Pooled false alarms: 45/144 = 31.25% [24.24%, 39.23%]
  - Code4rena false alarms: 21/44 = 47.73% [33.75%, 62.06%]
  - Sherlock false alarms: 24/100 = 24.00% [16.69%, 33.24%]
  - Pooled duplicate recall@5: 255/696 = 36.64% [33.14%, 40.28%]
    (Wilson 95% half-width = 3.5704 percentage points, `Z = 1.959964`)
- Data role: **IN-SAMPLE (DEV) only**. All six corpora under `eval/benchmark/`
  are in-sample. Held-out is NOT run in Round 2. Dup-Bench FINAL is NOT
  opened or run.

## 2. Candidate (exactly one): `min_shared = 4`

### Rule

Keep the shipped identifier extractor, stop-word list, generic document
frequency rule (`GENERIC_DF_PERCENT = 20`), and `specific_symbols >= 2` /
`shared_symbols >= 2` requirements in `src/match/mod.rs` unchanged.

Add a configurable minimum total shared-identifier threshold `min_shared` on
`Ranked::shared_identifiers.len()` (the count of specific shared symbols plus
non-specific shared symbols plus shared file/path identifiers):

- Baseline (default): `min_shared = 2` (exact existing behaviour).
- Candidate: `min_shared = 4` (a prior item is returned by `priorart check`
  only if it shares at least 4 total identifiers with the finding, while still
  satisfying `specific_symbols >= 2`).

### Configuration

Expose `min_shared` on `priorart check` via:
- CLI option `--min-shared <N>` (optional), and
- environment variable `PRIORART_CHECK_MIN_SHARED=<N>` (read when
  `--min-shared` is not passed).

When neither is set, `min_shared` defaults to `2` (`MIN_SHARED_IDENTIFIERS`),
preserving baseline behaviour. Values below `2` are rejected with an error.

### Rationale from A1 classes and A2 paper predictions

In `eval/benchmark/a1_labels_ai.json` (single-reader `ai`, in-sample, 45
false alarms vs 45 rank-1 true duplicates):
- False alarms are dominated by class `a` same function / different bug
  (16/45 = 35.6%), class `c` contract or file only (12/45 = 26.7%), class `b`
  shared library/standard symbol (10/45 = 22.2%), and class `d` generic term
  (7/45 = 15.6%); class `e` boilerplate = 0/45.
- Rank-1 true duplicates are dominated by class `f` same function / same bug
  (38/45 = 84.4%), with class `b` 4/45 (8.9%) and class `c` 3/45 (6.7%).

On `eval/benchmark/fa_features.json` (rank-1 lower bound on false alarms kept):
- A2 rule D1 (`n >= 3 or path`) keeps 31/45 pooled false alarms (21.5%) and
  17/21 Code4rena false alarms (17/44 = 38.6%), which already fails the
  Code4rena < 35% gate on paper.
- A2 rule D3 (`n >= 3 or title or body`) keeps 34/45 pooled (23.6%) and
  18/21 Code4rena false alarms (18/44 = 40.9%), also failing Code4rena < 35%
  on paper.
- A2 rule D2 (`title or body`) keeps 18/45 pooled (12.5%) and 10/21 Code4rena
  (22.7%), but drops 13/45 (28.9%) of rank-1 true duplicates.
- `min_shared = 4` keeps 22/45 pooled false alarms (22/144 = 15.3%) and 14/21
  Code4rena false alarms (14/44 = 31.8% < 35%) — dropping 7/10 class `b`,
  5/7 class `d`, 7/16 class `a`, and 4/12 class `c` false alarms — while
  keeping 40/45 (88.9%) rank-1 true duplicates (35/38 = 92.1% of class `f`).
  Because total shared identifiers is nearly monotonic with the existing sort
  key, rank-2..5 false-alarm leakage is expected to be smaller than for
  prose-location rules.

## 3. Exact measurement commands (IN-SAMPLE)

Build release binary:
```bash
cargo build --release --locked
```

Baseline verification (same binary, default `min_shared = 2`):
```bash
bash eval/benchmark/measure_p1c.sh target/release/priorart
```

Candidate measurement (same binary, `min_shared = 4`, IN-SAMPLE):
```bash
PRIORART_CHECK_MIN_SHARED=4 bash eval/benchmark/measure_p1c.sh target/release/priorart
```

## 4. DEV gate (verbatim + exact derived thresholds)

All four conditions must hold on the six in-sample corpora:

1. **Pooled false-alarm point estimate below 25%:**
   `<= 35/144` (24.31%; `36/144 = 25.00%` fails).
2. **Code4rena false alarms below 35%:**
   `<= 15/44` (34.09%; `16/44 = 36.36%` fails).
3. **Duplicate recall@5 no lower than 255/696 minus its Wilson 95% half-width:**
   Baseline `255/696 = 36.6379%`, Wilson 95% `[33.1408%, 40.2817%]`,
   half-width `3.5704%`, floor `33.0675%` -> threshold count **`>= 231/696`**
   (`33.1897%`; `230/696 = 33.0460%` fails).
4. **No single corpus loses more than 10 percentage points of duplicate recall@5:**
   - Tapioca (`default`): baseline `35/64 = 54.69%` -> floor `44.69%` (`>= 29/64`)
   - PoolTogether: baseline `32/85 = 37.65%` -> floor `27.65%` (`>= 24/85`)
   - Maia: baseline `87/289 = 30.10%` -> floor `20.10%` (`>= 59/289`)
   - Panoptic: baseline `38/80 = 47.50%` -> floor `37.50%` (`>= 30/80`)
   - Party: baseline `40/132 = 30.30%` -> floor `20.30%` (`>= 27/132`)
   - Wildcat: baseline `23/46 = 50.00%` -> floor `40.00%` (`>= 19/46`)

Wilson 95% intervals are reported for every rate.

### Decision rule

- **PASS:** earns a held-out run, which requires the owner's separate approval.
  Held-out is **not** run in Round 2.
- **FAIL:** report the rejection with numbers. Do **not** try a second
  candidate in Round 2.

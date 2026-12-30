# A1 False-Alarm Taxonomy Rubric (AI Single-Reader)

Pre-registered before reading the 90 query/match texts.
Follows `eval/P3_PREREGISTRATION.md` §3 M5 and `eval/P3_AMENDMENT_1.md` (M5a).

## Disclosure & Provenance

- **Reader tag:** `ai` (single AI reader).
- **Not independent, not human, not two-reader.** This table does NOT satisfy a two-reader human gate and cannot be used to compute inter-rater kappa until an independent human second reader labels the same 90 rows.
- **Data role:** All six corpora under `eval/benchmark/` are **in-sample** (`eval/benchmark/BENCHMARK.md:816-823`). No precision claim is made from these labels.

## Sample Selection (Deterministic, Pre-Stated)

Exact 90 rows frozen in `eval/benchmark/fa_features.json` (45 false alarms + 45 rank-1 true duplicates):
- **False alarms (45):** Every paid+unique finding across the six corpora (`default`/Tapioca 15, `maia-c4` 8, `panoptic-c4` 6, `party-c4` 3, `wildcat-c4` 4, `pooltogether` 9) where `priorart check` produced a non-empty `prior_art` against `dossier-a`.
- **Contrast sample (45):** Equal-sized per-corpus sample of judged duplicates whose expected representative is returned at rank 1 against `dossier-b`, drawn deterministically with `random.Random("p3-a1:" + corpus).sample` from the rank-1 hits sorted by id (exact rule of `eval/P3_AMENDMENT_1.md` §3).

## Fixed Classes (M5, `eval/P3_PREREGISTRATION.md:93-96`)

Every row is assigned exactly one primary class from `(a)`–`(f)`, plus a short note and the recorded occurrence locations of each shared identifier (`title`, `root_cause`, `code_ref`, `boilerplate`):

- **`a` — `same_function_different_bug`**: The query finding and the rank-1 matched prior-art finding refer to the same specific protocol function (or entry point / hook) and share that function's identifier(s), but describe **different bugs / vulnerability mechanisms**. (Applies to false alarms; cannot apply to a true duplicate of the same bug.)
- **`b` — `shared_library_symbol`**: The match is driven primarily by shared standard, library, or external-protocol symbols (e.g., ERC-20/4626/721 methods, OpenZeppelin/Solmate helpers, LayerZero/Uniswap/Chainlink interface names, standard math helpers like `mulDiv`/`toAmount`) rather than a shared protocol-specific function.
- **`c` — `contract_or_file_only`**: The match is driven primarily by a shared contract name or file/path name (with no shared specific vulnerable function explaining the match; the two findings touch different functions or components of the same contract/file).
- **`d` — `generic_term`**: The match is driven primarily by generic programming, Solidity, or DeFi identifiers/terms (e.g., `amount`, `balance`, `fee`, `price`, `owner`, `user`, `withdraw`, `deposit`, `precision`) that do not uniquely pinpoint a shared protocol function, library symbol, or contract.
- **`e` — `boilerplate_only`**: Every shared identifier in the query occurs **only** in boilerplate (report title template, recommendation/mitigation section, links/URLs, or template headings) and not in the root-cause description or vulnerable code references.
- **`f` — `other`**: Does not fit `a`–`e`, with a mandatory structured note. Specifically:
  - For **contrast true duplicates** where the query and rank-1 representative share the same protocol-specific function/logic for the **same bug**, assign `f` with note prefix `same_function_same_bug: ...` (keeping `a` strictly for *different* bugs).
  - For false alarms where the match is actually a related/overlapping prior finding, a shared state variable/struct across different functions, or another mechanism not covered by `a`–`e`, assign `f` with an explicit explanation.

## Tie-Breaking Order (Applied Top-Down)

When a row shares multiple identifiers across categories:
1. If all shared identifiers occur only in boilerplate in the query -> **`e`**.
2. If the shared identifiers include a specific protocol function/entry point where both findings live:
   - False alarm (different bug) -> **`a`**.
   - Contrast true duplicate (same bug) -> **`f`** (`same_function_same_bug`).
3. Else if the match is driven by standard/library/external-interface symbols -> **`b`**.
4. Else if the match is driven by a shared contract name or file path -> **`c`**.
5. Else if the match is driven by generic variable/DeFi terms -> **`d`**.
6. Else -> **`f`** with note.

## Per-Row Schema (`eval/benchmark/a1_labels_ai.json`)

- `corpus`, `id`, `kind` (`false_alarm` or `true_dup_rank1`), `rank1_match_id`
- `shared_identifiers`: list of shared identifiers from `priorart check`
- `identifier_locations`: map from identifier to subset of `["title", "root_cause", "code_ref", "boilerplate"]`
- `class`: one of `"a"`, `"b"`, `"c"`, `"d"`, `"e"`, `"f"`
- `class_name`: human-readable class name
- `note`: concise justification citing the shared identifiers and why the two findings are/aren't the same bug
- `reader`: `"ai"`

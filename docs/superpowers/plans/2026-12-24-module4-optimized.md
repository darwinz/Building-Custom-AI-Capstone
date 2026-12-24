# Module 4 RiskLens Optimized Analyst Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill Stage 4 (D4.1–D4.4 and the standalone checkpoint) of `capstone_starter.ipynb` so all five C4 criteria can be Met, with the gate frozen and pushed before any compressed model generates a report.

**Architecture:**
- Learner code lives in notebook cells. Plain-Python cells start with `# M4-PURE: <name>`, and `tests/test_module4.py` runs them on CPU.
- `scripts/m4_gate.py` runs the notebook's own setup and gate cells on the Mac to freeze `evidence/gate_v1.json`. `scripts/m4_review.py` builds the paired-report sheet and freezes the review.
- GPU cells are syntax-checked locally and run by Brandon in one Colab T4 session: step 2a (GPU work), a review pause, then step 2c after Runtime → Restart session.

**Tech Stack:** Python 3.12, pytest, nbformat, numpy. Colab T4 with the notebook's pins: transformers 5.22.0, peft 0.21.2, bitsandbytes 0.50.2, sentence-transformers 6.2.0.

**Spec:** `docs/superpowers/specs/2026-12-24-module4-optimized-design.md`. Read it first; §n refers to it. Rubric and cell map: `../build-custom-ai-notes/MODULE-4-RUBRIC.md`, `MODULE-4-STARTER-MAP.md`, `MODULE-4-S6-PROJECT.md`.

## Global Constraints

- **Branch:** `module4-optimized`. Nothing goes to `main` until the Module 2 grade is back. Push only to `origin`.
- **Pushes and tags wait for Brandon at each ⛳.** Commits run as written once this plan is approved. They end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Never edit** GIVEN cells, any Stage 1–3 cell, the Module 5 cells or the `📊 Evaluation · Stage 4` cell. Editable: the five Stage 4 workspace code cells (upstream indices 90, 92, 94, 96, 98) and new cells inserted between the `**Module 3 checkpoint:**` markdown cell and the `# Module 5 ·` heading. Headings stay unchanged. Find cells by heading or marker, never by index.
- **Never run** any Module 1–3 evaluation, judge, training or probe cell.
- **Gate values (approved by Brandon 2026-12-24, copy exactly):** format `3.6` percentage points; content `2.0` (cosine difference × 100); intended arm `"folded_nf4"`, fallback order `folded_int8`, then the Module 3 reference; price `0.35`, read from cell 4's `GPU_PRICE_PER_H` line; price source "Google Cloud Compute Engine on-demand NVIDIA T4, 1 GPU, US regions, checked 2026-12-24; GPU only, excludes host VM vCPU/RAM, storage and idle time; an assumption, not a bill".
- **Pins:** base `Qwen/Qwen2.5-1.5B-Instruct` @ `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`; adapter `darwinz/risklens-analyst-qwen2.5-1.5b-lora` @ `1314c1000791fcd99f4237c019d18a335fe6d394`, subfolder `analyst-lora-adapter`, SHA-256 from `evidence/m3_config.json` → `payload.run_a.adapter_sha256`; embedder `BAAI/bge-small-en-v1.5` @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, CPU, normalized, no prefix.
- **Generation (every arm):** `analyst_messages()` (prompt `m3_p3`), greedy, `max_new_tokens=350`, float16, `pad_token_id=eos`. 28 test rows from `evidence/analyst_data_split_v1.json` → `payload.test`, in file order. Warm-ups: the first 2 IDs of `payload.validation`, untimed and unscored.
- **Arms:** `ARMS = ["reference", "folded_half", "folded_int8", "folded_nf4"]`; `CANDIDATES = ["folded_int8", "folded_nf4"]`; `folded_half` is the control and the footprint denominator.
- **Seed** 42. Footprints in bytes, shown in MiB (÷ 2**20).
- **Commands:**
  - `PY` = `uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python3 -I`
  - Tests: `PY -m pytest -q`. Notebook check: `PY scripts/check_notebooks.py`. Both pass before every commit.

## Evidence files (names every task uses)

| File | Written by | Shape (top-level keys) |
|---|---|---|
| `evidence/gate_v1.json` | `scripts/m4_gate.py` via `freeze_record` | `created_utc`, `sha256`, `payload` = the `GATE` dict (§2) |
| `evidence/m4_build_v1.json` | D4.2 cell | `fold_recipe`, `folded_files` (relpath → SHA-256), `versions`, `gpu`, `fold_seconds`, `drive_copy` |
| `evidence/m4_arm_<arm>_v1.json` (4) | D4.2 cell, one per arm, written only after all 28 rows | `arm`, `identity` (checks), `footprint_bytes`, `peak_bytes`, `warmups`, `records` (list of `{"id", "text", "new_token_ids", "new_tokens", "prompt_tokens", "seconds", "hit_limit"}`) |
| `evidence/m4_quality_v1.json` | D4.3 quality cell | `scores` (arm → `format_rate`, `n_format_ok`, `content_cosine`), `verdicts` (candidate → `quality_gate` result), `control` (`folded_half` result, no ship verdict), `determinism` |
| `evidence/m4_bench_v1.json` | D4.4 cell | arm → `latency` (GIVEN `latency_summary`), `throughput_tok_s`, `cost_per_1000`, `p50_cost_proxy`, `prompt_tokens` / `new_tokens` (min, mean, max), `assumptions` |
| `evidence/m4_review_v1.json` | `scripts/m4_review.py freeze` via `freeze_record` | `arms` (arm → `rows`, `unsupported_change`), `confirmed_by`, `confirmed_utc` |
| `evidence/m4_decision_v1.json` | decision cell | `chosen`, `fell_back`, `rejected` (arm → reason), `links`, `gate_sha256` |
| `evidence/m4_reload_v1.json` | reload cell | `arm`, `row_id`, `format_ok`, `matches_2a`, `seconds` |
| `evidence/m4_checkpoint_v1.json` | checkpoint cell | `table` (one row per arm), `decision`, `fallback`, `limits` |

## Review Focus

1. **A report that is empty or hits the 350-token limit.** It counts as a format failure, stays in the denominator, and its actual token IDs (not 350) go into throughput. Task 2: `test_empty_and_truncated_reports_stay_in_denominator`.
2. **Kernel restart partway through the arm loop.** Arms with a saved file are skipped, and a half-finished arm leaves no file. Task 2: `test_arms_to_run_skips_saved_arms`; Task 4: `test_arm_file_written_after_all_rows`.
3. **A stale model serves the contract.** After a fallback, `analyst_report_compressed` must serve the decision's arm, never `GATE["arm_to_ship"]` or an object left from step 2a. Task 5: `test_serving_plan_follows_decision_not_gate`.
4. **Module 3 cells rerun in the Module 4 session write evidence.** Every Module 3 cell on the session list must write nothing under `TRAIN_MODE="load"`. Task 6: `test_session_m3_cells_write_nothing`.
5. **The embedding model on the Hub moves.** Content scoring refuses any revision but the pin. Task 2: `test_content_refuses_other_embedder_revision`.

---

### Task 1: Harness, setup cell and workspace release

**Files:** Create `tests/test_module4.py`. Modify `tests/m1_given_cells.json`, `capstone_starter.ipynb`.

**Interfaces:**
- Produces `pure_namespace(*names) -> dict` in the test file, same as Module 3's but with marker `# M4-PURE: <name>` and `__name__ = "m4_test"`.
- Produces cell `# M4-PURE: setup`, inserted directly after the `**Module 3 checkpoint:**` markdown cell. It holds `M4_EVIDENCE_MODE = "run"`, `FOLD_MODE = "create"`, `FOLDED_DIR = "/content/analyst-folded-fp16"`, `DRIVE_FOLDED_DIR = "analyst-folded-fp16"` (relative to Drive `RiskLens/`), `EMBEDDER_PIN`, `ARMS`, `CANDIDATES`, `ARM_SETTINGS` and `m4_guard(path, mode=None) -> bool`, with the same rules as `m3_guard`.
  - `ARM_SETTINGS`: `"folded_half": {}`, `"folded_int8": {"load_in_8bit": True}`, `"folded_nf4": {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_use_double_quant": True, "bnb_4bit_compute_dtype": "float16"}`.
  - It also holds the Colab folder check under `if __name__ != "m4_test":`.

- [ ] **Step 1:** Write the tests:
```python
def test_stage4_headings_present():
    for h in ["✏️ D4.1", "D4.2 ·", "✏️ D4.3", "D4.4 ·", "Module 4 standalone checkpoint", "📊 Evaluation · Stage 4"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h
def test_given_stage4_eval_still_guarded():
    cell = next(c for c in nb.cells if c.source.startswith("# Combined Stage 4 / Module 5 check"))
    recorded = json.loads((ROOT / "tests/m1_given_cells.json").read_text())
    assert hashlib.sha256(cell.source.encode()).hexdigest() in recorded["hashes"]
    assert {90, 92, 94, 96, 98} <= set(recorded["excluded_upstream_indices"])
def test_m4_guard_modes(tmp_path):  # run+missing -> True; run+exists -> FileExistsError; load+exists -> False; load+missing -> FileNotFoundError; other -> ValueError
def test_setup_values():            # ARMS, CANDIDATES, ARM_SETTINGS exactly as in Global Constraints; FOLD_MODE == "create"
```
- [ ] **Step 2:** Run `PY -m pytest tests/test_module4.py -q`. Expect failures for the excluded indices and `KeyError: 'setup'`.
- [ ] **Step 3:** Remove the five workspace hashes (found by hashing the five scaffold cells, not by position) and append 90, 92, 94, 96, 98. Insert the setup cell with a scratch script that loads and writes the notebook as raw JSON (`json.dumps(nb, indent=1, ensure_ascii=False) + "\n"`), as in Module 3.
- [ ] **Step 4:** Run the suite and the notebook check. Expect PASS. Commit `feat(M4): Stage 4 harness, setup cell and workspace release`.

### Task 2: Pure measures (`# M4-PURE: measures`)

**Files:** Modify the notebook (insert after `# M4-PURE: setup`). Test: `tests/test_module4.py`.

**Interfaces (all produced here, all plain Python and numpy):**
- `arms_to_run(arms, exists) -> list[str]`: the arms in order whose `evidence/m4_arm_<arm>_v1.json` doesn't satisfy `exists(path)`.
- `arm_path(arm) -> str`.
- `check_embedder(revision) -> None`: raises `ValueError` naming both revisions unless it equals `EMBEDDER_PIN`.
- `mean_cosine(report_vecs, reference_vecs) -> float`: rowwise dot product of normalized vectors, then the mean. Raises if the shapes differ.
- `arm_scores(records, reference_texts, embed, format_ok) -> dict`: `format_rate` (unrounded), `n_format_ok`, `n`, `content_cosine`, using `embed(list[str]) -> ndarray` (normalized). Empty text counts as a format failure.
- `footprint_ratio(half_bytes, arm_bytes) -> float`.
- `throughput(records) -> dict`: `total_new_tokens`, `total_seconds`, `tok_per_s` = total ÷ total, `per_row_tok_per_s` (min, mean, max), `n_hit_limit`.
- `length_summary(values) -> dict`: min, mean, max.
- `determinism_diff(new, old) -> dict`: `{"same": int, "different": [ids]}` over IDs in both. Raises if the ID sets differ.
- `folded_hashes(folder) -> dict[str, str]`: relative path → SHA-256 for every file.
- `check_folded(recorded, current) -> None`: raises `ValueError` listing each mismatched or missing file with both hashes.
- `review_rows(ids, fmt_ref, fmt_arm, n=6, seed=42) -> list[str]`: `n` IDs sampled with `random.Random(seed)`, plus every ID where the two format flags differ, in test order without repeats.
- `decide(verdicts, reviews, order=("folded_nf4", "folded_int8")) -> dict` (§6): the first arm in `order` that has verdict `"PASS"` and a review with `unsupported_change is False` becomes `chosen`; otherwise `"reference"`. Sets `fell_back = chosen != order[0]`, and `rejected` gives each skipped arm `"failed gate"` or `"review found unsupported change"`. Raises `ValueError` if an arm that passed the gate and is reached in `order` has no review.

- [ ] **Step 1:** Write the tests:
```python
def test_empty_and_truncated_reports_stay_in_denominator():
    recs = [{"text": "", "new_tokens": 0, "seconds": 1.0, "hit_limit": False},
            {"text": GOOD, "new_tokens": 350, "seconds": 2.0, "hit_limit": True}]
    s = arm_scores(recs, [GOOD, GOOD], fake_embed, format_ok); assert (s["n"], s["n_format_ok"]) == (2, 1)
    t = throughput(recs); assert t["total_new_tokens"] == 350 and t["n_hit_limit"] == 1 and t["tok_per_s"] == 350 / 3.0
def test_arms_to_run_skips_saved_arms():          # exists true for reference and folded_half -> ["folded_int8", "folded_nf4"]
def test_content_refuses_other_embedder_revision():  # check_embedder(EMBEDDER_PIN) ok; "abc" -> ValueError containing both
def test_mean_cosine_on_small_vectors():          # identical -> 1.0; orthogonal pair -> 0.5 mean of [1, 0]; shape mismatch -> ValueError
def test_footprint_ratio():                       # (3000, 1000) -> 3.0
def test_determinism_diff():                      # one changed text -> {"same": 1, "different": ["b"]}; differing ids -> ValueError
def test_folded_hash_check(tmp_path):             # match passes; changed byte -> ValueError naming file and both hashes; missing file -> ValueError
def test_review_rows():                           # 28 ids, flags differ at one id outside the sample -> 7 ids, repeatable, test order
def test_decide_branches():
    assert decide({"folded_nf4": "PASS", "folded_int8": "PASS"}, {"folded_nf4": {"unsupported_change": False}})["chosen"] == "folded_nf4"
    # nf4 FAIL, int8 PASS + clean review -> folded_int8, fell_back True, rejected == {"folded_nf4": "failed gate"}
    # nf4 PASS but unsupported change, int8 FAIL -> "reference", both rejected with their reasons
    # both FAIL -> "reference"
def test_decide_requires_review_for_passing_arm():  # nf4 PASS, no review -> ValueError
```
- [ ] **Step 2:** Run them. Expect `KeyError: 'measures'`.
- [ ] **Step 3:** Implement the cell.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(M4): pure measures, decision rule and hash checks`.

### Task 3: The gate cell and `scripts/m4_gate.py`

**Files:** Modify the notebook (the D4.1 workspace, upstream 90). Create `scripts/m4_gate.py`. Test: `tests/test_module4.py`.

**Interfaces:**
- Consumes `ARM_SETTINGS`, `CANDIDATES`, `EMBEDDER_PIN` (Task 1) and `GPU_PRICE_PER_H`, which comes from cell 4 in Colab and from the script on the Mac.
- The D4.1 cell keeps its first line (`# D4.1 — complete and preserve BEFORE compressed-model scoring.`). It removes the `raise NotImplementedError` and builds `GATE` with every key in §2's table. `candidates` holds the names only, because the GIVEN Stage 4 cell reads it. `candidate_settings` holds `ARM_SETTINGS` for the two candidates, and `control_settings` holds `folded_half`'s. `rows` reads `evidence/analyst_data_split_v1.json` (test IDs in order, plus the file's `sha256`). `reference` reads the adapter SHA-256 from `evidence/m3_config.json`. `decision_rule` describes §6 in words. Then it calls `GATE_RECORD = freeze_record("evidence/gate_v1.json", GATE)` and prints `GATE_RECORD["created_utc"]` and `GATE_RECORD["sha256"]`.
- `scripts/m4_gate.py` (no subcommands): reads the `GPU_PRICE_PER_H = <number>` line from cell 4 with a regex, then execs `# M4-PURE: setup` and the D4.1 cell into a namespace built from `risklens_support`, with cwd set to the repo root. It prints the record. Run it with `PY scripts/m4_gate.py`.

- [ ] **Step 1:** Write the tests:
```python
def test_gate_holds_approved_values(tmp_path, monkeypatch):   # exec the cell in tmp cwd with copies of the two evidence files
    g = gate_ns["GATE"]
    assert (g["max_format_drop_pts"], g["max_content_drop_pts"]) == (3.6, 2.0)
    assert g["format_units"] == "percentage points" and g["content_units"] == "cosine difference multiplied by 100"
    assert g["arm_to_ship"] == "folded_nf4" and g["candidates"] == ["folded_int8", "folded_nf4"]
    assert g["gpu_price_per_h"] == 0.35 and "checked 2026-12-24" in g["price_source"]
    assert len(g["rows"]["ids"]) == 28 and g["content_proxy"]["revision"] == EMBEDDER_PIN
    assert g["candidate_settings"]["folded_nf4"]["bnb_4bit_quant_type"] == "nf4"
def test_gate_passes_given_quality_gate_inputs():  # quality_gate(ref, cand, GATE) runs; 1 of 28 lost -> PASS; 2 of 28 lost -> FAIL
def test_gate_has_no_none():                       # no None anywhere in the payload
def test_price_read_from_cell_4():                 # the script's regex returns 0.35 from the real notebook
```
After the freeze in Task 4, add:
```python
def test_frozen_gate_matches_cell():               # stable_hash(gate cell payload) == evidence/gate_v1.json["sha256"]
```
- [ ] **Step 2:** Run them. Expect FAIL.
- [ ] **Step 3:** Implement the cell and the script. Write `use_case` and `rationale` from the spec's Intent and "Decided by Brandon": the one-row arithmetic (1 of 28 = 3.57 points), why content is stricter than the course's practice value of 5, and the price assumption and exclusions.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(D4.1): gate cell and freeze script`.

### Task 4: ⛳ Freeze and push the gate

- [ ] **Step 1:** Run `PY scripts/m4_gate.py`. It writes `evidence/gate_v1.json`. Add `test_frozen_gate_matches_cell`, then run the suite and notebook check.
- [ ] **Step 2:** Commit `D4.1: freeze the gate before any compressed scoring`.
- [ ] **Step 3: ⛳** Ask Brandon to approve pushing `module4-optimized` and the tag `m4-gate-frozen` to `origin`. After the push, record the GitHub commit time with `gh api repos/darwinz/Building-Custom-AI-Capstone/commits/<sha> --jq .commit.committer.date`. That date is the outside chronology evidence.

### Task 5: Serving cells (GPU; syntax-checked locally)

**Files:** Modify the notebook. Test: `tests/test_module4.py`.

**Cells, in order:**

| Where | Cell (first line) | What it does |
|---|---|---|
| After `# M4-PURE: measures` | `# M4: serving helpers` | Definitions only, safe to run in 2a and 2c. `timed_generate(model, tokenizer, user_text) -> dict` follows §4: synchronize, `perf_counter`, chat template from `analyst_messages`, greedy, 350; returns the record fields. `load_folded(arm, folder) -> (model, tokenizer)` uses `BitsAndBytesConfig(**ARM_SETTINGS[arm])` (none for `folded_half`), `dtype=torch.float16`, `device_map={"": 0}`. `free_gpu()` runs `del`, `gc.collect()`, `empty_cache()` and `reset_peak_memory_stats()`. `identity_checks(model, arm) -> dict` records LoRA layer count (0 for folded arms; for the reference, only adapter `run_a`, active), parameter dtypes and quantization classes. `fold_to(folder)` follows §2's recipe: float32 on CPU, `PeftModel` at the pinned revision, `merge_and_unload()`, `.half()`, `save_pretrained(safe_serialization=True)` plus the tokenizer. |
| D4.2 workspace (upstream 92) | `# D4.2 — your work goes here` (first line kept) | If `"reference"` is in `arms_to_run`, run warm-ups and the 28 rows on `analyst_model`, write its arm file, then `free_gpu()` after deleting `analyst_model`. **Fold:** under `FOLD_MODE`, either `fold_to(FOLDED_DIR)`, write `m4_build_v1.json`, and copy to `DRIVE_FOLDED_DIR` and check the copy's hashes; or, for `"load"`, `check_folded` against the build record. Then load each remaining arm, run checks, footprint (`get_memory_footprint()`), warm-ups and the 28 rows; read `max_memory_allocated()`; write the arm file; free. |
| D4.3 workspace (upstream 94) | `# D4.3 — your work goes here` (first line kept) | `serving_plan(decision_path, build_path, local_dir, drive_dir) -> dict` is plain Python. It returns `{"arm", "settings", "folder"}` from the decision record: the local folder if its hashes check, else the Drive copy if its hashes check, else `"refold"`. It raises `FileNotFoundError` without a decision record. `analyst_report_compressed(defect_note, evidence)` builds its model on the first call from `serving_plan` and caches it in a module-level `_COMPRESSED`. It refolds and checks on `"refold"`. It calls `analyst_report` when the plan's arm is `"reference"`, and otherwise uses `timed_generate(...)["text"]` on `make_input(defect_note, evidence)`. The docstring states that a fallback from `arm_to_ship` is served when the decision says so. |
| After D4.4's code cell | `# M4: reload check (run after Runtime → Restart session)` | Calls `analyst_report_compressed` for the first test row, checks `format_ok`, compares with that row's text in the chosen arm's file, and writes `m4_reload_v1.json` behind `m4_guard`. |

- [ ] **Step 1:** Write the tests:
```python
def test_serving_plan_follows_decision_not_gate(tmp_path):  # decision chosen "folded_int8" while GATE says nf4 -> arm and settings are int8's
def test_serving_plan_requires_decision(tmp_path):          # no decision file -> FileNotFoundError
def test_serving_plan_prefers_checked_local_then_drive(tmp_path)  # bad local hash + good drive -> drive; both bad -> "refold"
def test_arm_file_written_after_all_rows():                 # in the D4.2 cell, the arm write_json sits after the row loop, not inside it
def test_no_bench_or_new_token_cap_shortcut():              # serving cells never call bench( and never use max_new_tokens as a length
def test_contract_cell_has_no_stub():                       # no NotImplementedError; signature (defect_note, evidence)
```
Exec `serving_plan` by extracting its `def` with `ast` from the D4.3 cell. The rest of that cell needs torch.
- [ ] **Step 2:** Run them. Expect FAIL.
- [ ] **Step 3:** Implement the cells. Check `merge_and_unload`, `get_memory_footprint`, `BitsAndBytesConfig` and the `dtype=` argument against the pinned versions with Context7 first.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(D4.2-D4.3): fold, arm loop, shipped-arm contract and reload check`.

### Task 6: Scoring, benchmark, decision and checkpoint cells, plus the review script

**Files:** Modify the notebook. Create `scripts/m4_review.py`. Test: `tests/test_module4.py`.

**Cells, in order:**

| Where | Cell | What it does |
|---|---|---|
| Under `✏️ D4.3`, before the contract cell | `# D4.3 · Same-row quality and gate verdicts` | `check_embedder(EMBEDDER_REVISION)`. Loads the 4 arm files and the teacher references from `payload.test` (`output`). Runs `arm_scores` per arm, the GIVEN `quality_gate` for each candidate and the control, and `determinism_diff` of the reference against `m3_eval_outputs_v1.json` `run_a`. Writes `m4_quality_v1.json` and prints a table with counts beside rates. |
| D4.4 workspace (upstream 96) | `# D4.4 — your work goes here` (first line kept) | Per arm: GIVEN `latency_summary(seconds)`, `throughput`, GIVEN `cost_per_1000(mean, GATE["gpu_price_per_h"])`, a p50 proxy labeled as such, length summaries and the `assumptions` text from §4. Writes `m4_bench_v1.json`. |
| After D4.4 | `# M4: decision (run after the paired review is saved)` | Reads quality and review, runs `decide`, adds `links` (the quality, bench and arm file paths) and `gate_sha256`, and writes `m4_decision_v1.json`. |
| Checkpoint workspace (upstream 98) | `# Add your genuine standalone Module 4 checkpoint outputs here.` (first two lines kept) | `checkpoint_table(build, arms, quality, bench, decision, reload) -> list[dict]` comes from `# M4-PURE: measures`; add it there in this task. One row per arm: identity, footprint MiB, ratio, unrounded format rate, content proxy, drops, verdict (`"control"` for `folded_half`, `"reference"` for the reference), p50, p95, tok/s, cost. Writes `m4_checkpoint_v1.json` and calls `record_metrics("stage4_compression", ...)`. Never calls `analyze_product`. |

`scripts/m4_review.py` has two subcommands:
- `sheet <arm>`: reads `evidence/` and writes `data/m4_review_sheet_<arm>.md` with input, reference report and arm report side by side for `review_rows(...)`.
- `freeze`: validates `data/m4_review.json` (every sheet row has all five checks, `unsupported_change` is a bool, `confirmed_by` is not empty) and freezes it to `evidence/m4_review_v1.json`.

- [ ] **Step 1:** Write the tests:
```python
def test_checkpoint_table_rows():                 # fixture files -> 4 rows; folded_half verdict "control"; ratio of folded_half == 1.0; format rate unrounded
def test_checkpoint_never_calls_analyze_product()
def test_cost_uses_mean_not_p50():                # in the D4.4 cell, cost_per_1000 receives latency["mean"]
def test_session_m3_cells_write_nothing():        # each M3 cell on the session list: every write_json/freeze_record/record_metrics/save_pretrained call sits under TRAIN_MODE == "train" or an m3_guard branch
def test_review_freeze_validation(tmp_path):      # missing check -> error; non-bool unsupported_change -> error; good file freezes
def test_stage4_cell_order():                     # setup < measures < serving helpers < D4.1 < D4.2 < quality < contract < D4.4 < decision < reload < checkpoint < "# Module 5 ·"
```
- [ ] **Step 2:** Run them. Expect FAIL.
- [ ] **Step 3:** Implement the cells and script. **The session list** (used by the test above and by Task 8) is cells 2, 4, 6, 12, 16, 18, 29 and 31 by heading, then `# M3-PURE: setup`, `rules`, `training`, the `# D3.4 · Train function` cell and the `# D3.4 · Train or load run A` cell. Put it in a module-level constant `M4_SESSION_M3_CELLS` (first lines) in the test file.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(D4.3-D4.4): scoring, benchmark, decision, checkpoint and review script`.

### Task 7: Technique note and method notes (C4.1, C4.4 text)

**Files:** Modify the notebook. Test: `tests/test_module4.py`.

- [ ] **Step 1:** Write the tests:
```python
def test_technique_note_covers_rubric_pairs():    # mentions data vs model parallelism, training vs inference optimization,
                                                  # teacher-output vs logit distillation, adapter folding vs multi-model merging, quantization,
                                                  # "bottleneck", and links to evidence/gate_v1.json and ARM_SETTINGS
def test_method_note_explains_latency():          # D4.4 markdown says lower precision may save memory without reducing latency, and why
```
- [ ] **Step 2:** Run them. Expect FAIL.
- [ ] **Step 3:** Insert a markdown cell `### Technique note (C4.1)` directly before the `✏️ D4.1` heading, with §7's content. Below the D4.4 code cell, add a markdown cell explaining the timing boundary, run count, warm-ups, small-sample labels and why bitsandbytes dequantization can make lower precision slower. Add a markdown runbook under the setup cell: session cells by heading, the 2a/2b/2c steps and the restart.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `docs(C4.1): technique note, method notes and session runbook`.

### Task 8: ⛳ The Colab session (Brandon runs every cell)

- [ ] **Step 1:** Claude confirms `m4-gate-frozen` is on GitHub. Brandon disconnects old runtimes, opens a fresh T4 runtime, uploads `evidence/gate_v1.json` to Drive `RiskLens/evidence/`, and confirms Drive still has the Module 3 evidence files.
- [ ] **Step 2 (2a):** Run the session list by heading, then setup, measures, serving helpers, D4.1 (it must print the frozen `created_utc`, not a new one), D4.2, the D4.3 quality cell and D4.4. On a kernel restart, rerun from setup: saved arms are skipped. On a lost VM, use a new `_v2` run (spec §1).
- [ ] **Step 3 (2b): ⛳** Claude reads the arm files from the Drive mount (`~/Library/CloudStorage/GoogleDrive-…/My Drive/RiskLens/evidence/`). Claude runs `PY scripts/m4_review.py sheet folded_nf4` (and `folded_int8` if nf4 failed the gate) and drafts `data/m4_review.json`. **Brandon reads the sheet and confirms or corrects.** Then run `freeze`, copy the frozen file to Drive and check its md5.
- [ ] **Step 4 (2c):** Brandon uses Runtime → Restart session. Rerun the session list, setup, measures and serving helpers. Then run the decision cell, the D4.3 contract cell, the reload check and the checkpoint cell.
- [ ] **Step 5:** Copy every new evidence file and the ledger from Drive, checking each md5. Splice only the Stage 4 cells from the downloaded notebook into HEAD's notebook (assert every other cell is byte-identical). Scan for secrets. Run the suite and notebook check, then commit `run: Module 4 session (fold, four arms, gate verdicts, decision, reload)`.

### Task 9: Write-ups and submission package

- [ ] **Step 1:** Fill in the decision note under the decision cell: chosen arm, rejected arms with reasons, fallback, and links to quality, memory and runtime numbers. Add the limits: cosine is a proxy; 28 rows; the rows were reused from Module 3; local timestamps; the assumed price. Use saved numbers only, with counts beside rates.
- [ ] **Step 2:** Add tests that recompute every number in the write-ups and the checkpoint table from the evidence files.
- [ ] **Step 3:** Write `submissions/module4/SUMMARY.md` on the Module 3 pattern: summary of at most 200 words, evidence map by criterion (C4.2 first), results, known issues. The known issues include that the GIVEN Stage 4 cell reads `GATE["arm_to_ship"]` in Module 5 if a fallback was chosen.
- [ ] **Step 4:** Dispatch one fresh reviewer on the most capable model (fable) for the whole branch against the C4 rubric, C4.2 first. Fix what holds up, recording each fix as a `Ruling:` in the ledger.
- [ ] **Step 5:** Run the suite and notebook check. Expect PASS. Commit `docs(D4.1-D4.4): write-ups, checkpoint and Module 4 submission summary`.
- [ ] **Step 6: ⛳** Ask Brandon to approve pushing and the tag `m4-submission-1`. Draft the campus description between em-dash lines. Brandon submits on campus. Merging to `main` waits for the Module 2 (and Module 3) grades.

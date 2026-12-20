# Module 3 RiskLens Fine-Tuned Analyst Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill Stage 3 (D3.1–D3.7) of `capstone_starter.ipynb` so all five C3 criteria can be Met, with test rows frozen and pushed before any training.

**Architecture:**
- Learner code lives in notebook cells. Plain-Python cells start with `# M3-PURE: <name>`, and `tests/test_module3.py` runs them on CPU.
- `scripts/m3_data.py` runs those same cells on the Mac to build the dataset (run 1), calling a local llama.cpp teacher.
- GPU and judge cells are syntax-checked locally and run by Brandon on a Colab T4 (runs 2 and 3).
- Colab never generates data. The card and data cells load the frozen files.

**Tech Stack:** Python 3.12, pytest, nbformat, numpy; llama.cpp with Mistral Small 3.2 24B; Colab T4 with transformers 5.22.0, trl 1.17.0, peft 0.21.2, bitsandbytes 0.50.2; anthropic 2.22.0 for the judge.

**Spec:** `docs/superpowers/specs/2026-12-20-module3-analyst-design.md`. Read it first; §n refers to it. Rubric and cell map: `../build-custom-ai-notes/MODULE-3-RUBRIC.md`, `MODULE-3-STARTER-MAP.md`.

## Global Constraints

- **Branch:** `module3-analyst`. Nothing goes to `main` until the Module 2 grade is back. Push only to `origin`.
- **Pushes, tags and publishing wait for Brandon at each ⛳.** Commits run as written once this plan is approved. They end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Never edit** GIVEN cells, any Stage 1 or Stage 2 cell, or the Module 4 text. Editable: the five Stage 3 workspaces and their markdown (headings unchanged). Insert new cells only between the `# STAGE 3` cell and the `**Module 3 checkpoint:**` cell. Find cells by heading or marker, never by index.
- **Never run** the Module 1 evaluation or the Module 2 upgrade, gold evaluation or judge cells.
- **Pins:**
  - Student: `Qwen/Qwen2.5-1.5B-Instruct` @ `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`
  - Teacher file: `Mistral-Small-3.2-24B-Instruct-2506-Q6_K.gguf` from `unsloth/Mistral-Small-3.2-24B-Instruct-2506-GGUF` @ `b750ec2299225e492f1bd27cab88a0a595fa848f`
  - Embedder: `BAAI/bge-small-en-v1.5` @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, CPU, normalized
- **Counts:** 39 products, 56 new documents, 296 notes. Train 12 + 176 + 48; validation 16 + 4; test 32 + 8.
- **Limits:** cosine 0.90 (drop when strictly greater); 512 bge tokens per full input; 350 Qwen tokens per report; 1,536 tokens per training example; at least 25 test rows; at least 100 training rows, 15–25% of them uncovered.
- **Seed** 42 everywhere. Teacher temperature 0.15. Student decoding is greedy.
- **Judge:** `claude-sonnet-5-5`, `max_tokens=16000`, effort `medium`, JSON schema output, `betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`. No sampling or `thinking` parameters. The key comes from Colab Secret `ANTHROPIC_API_KEY` and is never printed or saved.
- **Commands:**
  - `PY` = `uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python3 -I`
  - Tests: `PY -m pytest -q`. Notebook check: `PY scripts/check_notebooks.py`. Both pass before every commit.

## Data shapes (used by every task)

```python
# data/m3_product_docs.json: list of
{"source": "m3_steam_iron_spec", "product": "steam_iron", "split": "train", "kind": "doc",
 "text": "...", "facts": ["..."], "provenance": {"origin": "authored", "note": "fictional document written for Module 3"}}
# data/m3_scenarios.json: list of
{"id": "steam_iron-01", "product": "steam_iron", "product_type": "Steam iron", "split": "train",
 "covered": True, "case": "supported",            # supported | condition | not_established | uncovered
 "defect": "clogged_vents", "severity": "moderate",  # minor | moderate | severe | None
 "note": "Steam iron. clogged_vents: White crust fills the steam vents; moderate.",
 "key_docs": ["m3_steam_iron_service"]}           # nonempty for supported and condition
# row = scenario + {"evidence": str, "evidence_ids": [str], "n_trimmed": int, "input": make_input(note, evidence)}
# teacher record = {"id", "text", "finish_reason", "prompt_tokens", "completion_tokens"}
# final row in the split file = row + {"output": report}
```

`data/` holds drafts that may change before generation. `evidence/` holds the frozen copies.

## Review Focus

1. **Numbers written differently.** `1.`/`2)` list markers, `5kg` vs. `5 kg`, and `5` hiding inside `15` must not cause false rejections or false passes. Task 4: `test_number_check_tokens`.
2. **Text around the report.** A code fence or "Here is the report:" still passes `format_ok`, and would teach the student to add it. Reject it. Task 4: `test_report_must_start_with_heading`.
3. **Combined citations** such as `[m3_a, m3_b]` aren't matched as IDs. Reject them instead of treating them as missing. Task 4: `test_combined_citation_is_rejected`.
4. **A severity word inside the description** ("a severe-looking mark; minor") must not override the final one. Task 2: `test_note_severity_uses_last_word`.
5. **Colab drops out mid-judging.** Rerunning must keep finished judgments and call the judge only for the rest. Task 7: `test_judge_resume_skips_finished`.

---

### Task 1: Harness, setup cell and workspace release

**Files:** Create `tests/test_module3.py`. Modify `tests/m1_given_cells.json`, `capstone_starter.ipynb`.

**Interfaces:**
- Produces `pure_namespace(*names) -> dict` in the test file, same as Module 2's but with marker `# M3-PURE: <name>` and `__name__ = "m3_test"`.
- Produces cell `# M3-PURE: setup`, directly after the `# STAGE 3` cell: `M3_EVIDENCE_MODE = "run"`, `TRAIN_MODE = "load"`, `BASE_ID`, `BASE_REVISION`, `SIM_LIMIT = 0.90`, `MAX_INPUT_BGE = 512`, `MAX_NEW_TOKENS = 350`, `MAX_LENGTH = 1536`, `RUN_A_DIR = "analyst-lora-adapter"`, `RUN_B_DIR = "analyst-lora-adapter-lr1e-4"`, `HUB_REPO = None`, `HUB_REVISION = None`, and `m3_guard(path, mode=None) -> bool` (same rules as `m2_guard`).

- [ ] **Step 1:** Write the tests:
```python
def test_stage3_headings_present():
    for h in ["✏️ D3.2", "✏️ D3.1", "D3.4 ·", "✏️ D3.5", "✏️ D3.7", "📊 Evaluation · Stage 3"]:
        assert any(h in c.source for c in nb.cells if c.cell_type == "markdown"), h
def test_given_stage3_eval_still_guarded():
    cell = next(c for c in nb.cells if c.source.startswith("# D3.6 · Preserve all judge identities"))
    recorded = json.loads((ROOT / "tests/m1_given_cells.json").read_text())
    assert hashlib.sha256(cell.source.encode()).hexdigest() in recorded["hashes"]
    assert {77, 79, 81, 83, 85} <= set(recorded["excluded_upstream_indices"])
def test_m3_guard_modes(tmp_path):  # run+missing -> True; run+exists -> FileExistsError; load+exists -> False; load+missing -> FileNotFoundError; other -> ValueError
def test_training_is_off_by_default():
    assert pure_namespace("setup")["TRAIN_MODE"] == "load"
```
- [ ] **Step 2:** Run `PY -m pytest tests/test_module3.py -q`. Expect failures for the excluded indices and `KeyError: 'setup'`.
- [ ] **Step 3:** Remove the five workspace hashes (found by hashing the five scaffold cells, not by position) and append 77, 79, 81, 83, 85 to the excluded list. Add the setup cell with nbformat from a scratch script.
- [ ] **Step 4:** Run the full suite and the notebook check. Expect PASS.
- [ ] **Step 5:** Commit `feat(M3): Stage 3 harness, setup cell and workspace release`.

### Task 2: Rules and inputs (`# M3-PURE: rules`, `# M3-PURE: inputs`)

**Files:** Modify the notebook (both cells go after the `✏️ D3.1` heading, before its code cell). Test: `tests/test_module3.py`.

**Interfaces:**
- `rules` produces `PROMPT_VERSION = "m3_p1"`, `ANALYST_RULES: str`, `TEACHER_EXTRA: str`, `TEACHER_EXAMPLES: list[tuple[str, str]]` (two, for an uncovered product and a covered one, both outside the 39), `analyst_messages(user_text) -> list[dict]` (system + user) and `teacher_messages(user_text) -> list[dict]` (system with extras, the example turns, then user).
  - `ANALYST_RULES` states every rule in §3 "Report rules", including the 180-word limit and all seven headings in order.
- `inputs` produces:
  - `note_severity(note) -> str | None`: the word in the final `; <word>.` only
  - `check_inputs(docs, scenarios) -> None`: raises `ValueError` naming the offending ID
  - `split_pool(corpus, docs, split) -> list[dict]`: the 126 records plus that split's documents, as `source`/`text`/`kind` only
  - `build_row(scenario, retrieve_fn, count_bge) -> dict`: k = 4, then drops the lowest-ranked passage while the full input exceeds 512 tokens
  - `OWN_SHARED_DOCS = {"kettle": {...}, "toaster": {...}, "blender": {...}}` from §2
  - `coverage_problems(rows, docs) -> list[str]`: IDs of covered rows missing an own document or any `key_docs` entry

- [ ] **Step 1:** Write the tests. Build small synthetic documents and scenarios in a fixture, and make each `check_inputs` test break one thing:
```python
def test_note_severity_uses_last_word():
    assert note_severity("Mug. mark: A severe-looking mark on the side; minor.") == "minor"
    assert note_severity("Mug. mark: A severe-looking mark on the side.") is None
def test_rules_name_every_heading_in_order():
    pos = [ANALYST_RULES.index(h) for h in REQUIRED_SECTIONS]; assert pos == sorted(pos)
def test_teacher_examples_pass_own_checks():      # format_ok on both; products not in data/m3_scenarios.json
def test_teacher_never_sees_case_type():          # no message contains "supported", "not_established" or "uncovered" as a label
def test_check_inputs_accepts_good_fixture()
def test_check_inputs_rejects():                  # product in two splits; duplicate note; same product+defect twice; model number in a note;
                                                  # note not starting with product_type + ". "; severity field != note_severity; bottle outside test;
                                                  # uncovered train/validation defect equal to a bottle defect; supported case without key_docs
def test_split_pool_has_no_foreign_docs():        # train pool holds no validation/test document; len == 126 + that split's documents
def test_build_row_trims_lowest_ranked():         # fake counter over 512 until two passages are left -> n_trimmed == 2, evidence_ids are the top two
def test_build_row_round_trips():
    assert split_input(row) == (row["note"], row["evidence"])
def test_coverage_problems():                     # missing key doc and missing own doc flagged; policy_returns alone is not coverage; uncovered ignored
```
- [ ] **Step 2:** Run `-k "severity or rules or teacher or inputs or pool or row or coverage"`. Expect `KeyError: 'rules'`.
- [ ] **Step 3:** Implement both cells. Evidence lines are `- {source}: {text}` joined by newlines.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS (the `data/` comparison skips until Task 3).
- [ ] **Step 5:** Commit `feat(D3.1): report rules, scenario checks and evidence building`.

### Task 3: Author the documents and notes

**Files:** Create `data/m3_product_docs.json`, `data/m3_scenarios.json`, `data/m3_trial_scenarios.json` (10: training products, with defects not used in the 296), `data/m3_ood_probes.json` (3 notes naming near-miss models: KT-2100, TS-450, BL-950), `scripts/m3_data.py`.

**Interfaces:**
- Produces `scripts/m3_data.py` with subcommands. It executes the notebook's `setup`, `rules`, `inputs`, `teacher`, `checks` and `cleaning` cells plus Module 2's `bm25`, `fusion` and `retriever` cells, and reads the corpus from `evidence/rag_gold_v1.json`.
  - `inputs`: validate, retrieve, report coverage problems and trims, write `data/m3_rows.json`
  - Later subcommands come in Tasks 4 and 5.
- Run it with `uv run --no-project --python 3.12 --with sentence-transformers==6.2.0 --with nbformat==5.11.1 python3 -I scripts/m3_data.py <subcommand>`.

- [ ] **Step 1:** Write the content tests:
```python
def test_authored_counts():
    c = Counter((s["split"], s["covered"]) for s in scenarios)
    assert c == {("train", True): 188, ("train", False): 48, ("validation", True): 16, ("validation", False): 4, ("test", True): 32, ("test", False): 8}
    assert len(docs) == 56 and len({s["product"] for s in scenarios}) == 39
def test_case_mix_per_product():       # new products 4 supported, 2 condition, 2 not_established; kettle/toaster/blender 2 supported-or-condition, 2 not_established
def test_each_document_pair_has_six_facts()
def test_authored_files_pass_check_inputs()
def test_module1_wording_is_a_test_note():
    assert any(s["note"] == "Bottle. broken_large: A large crack on the rim; severe." for s in scenarios)
def test_about_one_in_five_notes_omit_severity():   # share between 0.15 and 0.25
def test_probes_absent_from_training():             # no scenario note or new document contains KT-2100, TS-450 or BL-950
```
- [ ] **Step 2:** Run them. Expect FAIL (files missing).
- [ ] **Step 3:** Write the files. Documents are 50–80 words, in varied styles, with invented part numbers that don't repeat across products. Notes describe only what can be seen.
- [ ] **Step 4:** Run the tests, then `m3_data.py inputs`. Reword notes listed as coverage problems, logging each as `{"id", "before", "after", "why"}` in `data/m3_rewording_log.json`, until it prints `coverage problems: 0`.
- [ ] **Step 5:** Commit `data(D3.1): 56 product documents and 296 defect notes, before any report exists`.

### Task 4: Teacher client and report checks (`# M3-PURE: teacher`, `# M3-PURE: checks`)

**Files:** Modify the notebook (after the inputs cell), `scripts/m3_data.py` and `.gitignore` (add `data/work/`). Test: `tests/test_module3.py`.

**Interfaces:**
- `teacher` produces `teacher_request(messages) -> dict` (temperature 0.15, seed 42, `max_tokens` 700) and `call_teacher(base_url, messages, opener=urllib.request.urlopen) -> dict` (POST `/v1/chat/completions`, returns a teacher record without `id`).
- `checks` produces `check_report(report, row, count_qwen, finish_reason="stop") -> list[str]`. Empty means pass. Reasons: `preamble`, `format`, `unknown_citation`, `combined_citation`, `no_citation`, `unsupported_number`, `severity`, `too_long`, `cut_off`.
  - Numbers and part codes are compared as whole tokens, after removing citations and line-start list markers, against the tokens in `row["input"]`.
  - `no_citation` applies only when `row["covered"]`.
- `m3_data.py` gains `trial` and `generate`. Both append each finished report to a `.jsonl` working file under `data/work/` (git-ignored) and skip IDs already there, so an interrupted run resumes.

- [ ] **Step 1:** Write the tests, starting from one `GOOD` report that passes:
```python
def test_good_report_passes():  assert check_report(GOOD, ROW, count) == []
def test_report_must_start_with_heading():
    assert "preamble" in check_report("Here is the report:\n" + GOOD, ROW, count)
    assert "preamble" in check_report("```markdown\n" + GOOD + "\n```", ROW, count)
def test_combined_citation_is_rejected():
    assert "combined_citation" in check_report(GOOD.replace("[m3_a]", "[m3_a, m3_b]"), ROW, count)
def test_number_check_tokens():
    # input holds "15 kg" and "CP-40": "5 kg" fails, "15kg" passes, "CP-41" fails, "1. Stop using it" passes, a digit inside a cited ID passes
def test_severity_follows_note_word():            # moderate + HIGH -> "severity"; a note without a word -> never "severity"
def test_citation_rules():                        # unknown ID; covered without citation; uncovered without citation passes
def test_length_and_cutoff():                     # 351 tokens -> "too_long"; finish_reason "length" -> "cut_off"
def test_call_teacher_parses_response():          # fake opener; request body has temperature 0.15, seed 42
def test_generate_resumes(tmp_path):              # 2 of 3 IDs already saved -> exactly one call
```
- [ ] **Step 2:** Run them. Expect `KeyError: 'teacher'`.
- [ ] **Step 3:** Implement. Count Qwen tokens with the pinned student tokenizer.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS.
- [ ] **Step 5:** Commit `feat(D3.1): teacher client and automatic report checks`.

### Task 5: Cleaning, split and card (`# M3-PURE: cleaning`; D3.1 and D3.2–D3.3 cells)

**Files:** Modify the notebook and `scripts/m3_data.py`. Test: `tests/test_module3.py`.

**Interfaces:**
- `cleaning` produces:
  - `dedup_text(row) -> str` = note + newline + output
  - `dedup_within(rows, vectors, limit=SIM_LIMIT) -> (kept, dropped)`: keeps the first; each dropped entry is `{"id", "nearest_id", "cosine"}`
  - `decontaminate(train, train_vecs, test, test_vecs, val, val_vecs, limit=SIM_LIMIT) -> (kept, dropped)`: adds `"against": "test" | "validation"`; a row over the limit for both counts as `test`
  - `max_cosine(a_vecs, b_vecs) -> float`
  - `clean_dataset(rows, records, review, encode, count_qwen) -> dict` with keys `split` (train, validation, test), `removed` (automatic, review, dedup, decontamination), `counts`, `max_train_test`, `max_train_validation`
  - `reconcile(counts) -> None`: raises unless every step's removals add up
  - `build_card(result, provenance) -> dict`: exactly the 12 GIVEN keys. `generation_strategy` and `frozen_split_record` also state who wrote the notes, the review rejections and the validation count.
- `m3_data.py` gains `check` (automatic checks), `review-sheet` (readable Markdown of candidates, test rows first) and `clean` (writes the §3 evidence files; the split and card use `freeze_record`).
- **Card cell** (`✏️ D3.2` workspace): loads the frozen card and split, sets `DATASET_CARD` and `analyst_test_rows`, keeps the GIVEN `WEEK3_RESULTS` dictionary, and prints both.
- **Data cell** (`✏️ D3.1` workspace): prints the count table, one retained pair, one rejected pair and the most similar remaining train/test pair; recomputes the maximum with `embedder` and asserts it is within 0.001 of the card; prints how many rows had passages trimmed and how many test rows hold a kettle, toaster or blender document.

- [ ] **Step 1:** Write the tests with small hand-made unit vectors:
```python
def test_dedup_keeps_first_and_uses_strict_limit():   # cosine exactly 0.90 stays; 0.91 goes, naming its nearest match
def test_decontaminate_never_touches_test_rows():     # inputs unchanged; only training IDs in dropped
def test_decontaminate_counts_test_and_validation_separately()
def test_clean_dataset_order_and_counts():            # 10 synthetic rows, one removal per step -> exact counts; reconcile passes
def test_reconcile_catches_missing_row():             # raises ValueError
def test_clean_dataset_stops_when_too_small():        # <25 test, <100 train, or uncovered share outside 15-25% -> ValueError naming which
def test_review_must_cover_every_candidate():         # a missing decision raises
def test_card_has_exact_given_keys_and_no_none()
def test_split_rows_work_with_given_helpers():        # split_input works and format_ok is True for every output
```
- [ ] **Step 2:** Run them. Expect `KeyError: 'cleaning'`.
- [ ] **Step 3:** Implement. `clean_dataset` takes minimum sizes as keyword arguments, defaulting to the Global Constraints, so tests can use small data.
- [ ] **Step 4:** Add a markdown paragraph under `✏️ D3.2`: the two comparisons and why, "a leakage heuristic, not proof of independence", the shared Module 2 records, and Claude's roles.
- [ ] **Step 5:** Run the suite and notebook check. Expect PASS. Commit `feat(D3.2-D3.3): cleaning, frozen split and dataset card`.

### Task 6: ⛳ Run 1 · data (Mac)

- [ ] **Step 1:** Download the teacher file at the pinned revision (19.3 GB), record its SHA-256 and `llama-cli --version`, then start `llama-server -m <file> --host 127.0.0.1 --port 8081 -c 8192 -np 1 --jinja`. Stop it at the end of the run.
- [ ] **Step 2: Trial.** Run `m3_data.py trial`. Pass: at least 8 of 10 clear the automatic checks, and Claude and Brandon judge at least 7 usable. **Brandon reads the 10.** Up to two prompt revisions (`m3_p2`, `m3_p3`), each on the same 10. If it still fails, stop and switch to Qwen2.5-7B with Brandon's OK.
- [ ] **Step 3:** Commit the locked prompt, then run `generate` for all 296, then `check`. Report pass counts and rejection reasons.
- [ ] **Step 4:** Claude reads every remaining report and records `{"id", "decision", "reason"}` in `data/m3_review.json`. **Brandon reads all test candidates and 20 seeded training reports.** Record Brandon's decisions separately. If more than 2 of the 20 are rejected, reread the rest.
- [ ] **Step 5:** Run `clean`. If it stops for size, write more notes for the named split and repeat for those only. If test rows are short, do this **before** the freeze.
- [ ] **Step 6:** Build the 3 probe inputs from the Module 2 corpus into `evidence/m3_ood_inputs_v1.json`.
- [ ] **Step 7:** Run the suite, which now also checks the real files: 25 or more test rows, maximum ≤ 0.90, no new document in two splits. Commit `run1: frozen test rows, dataset card and cleaning record (no training yet)`.
- [ ] **Step 8: ⛳** Ask Brandon to approve pushing the branch and tag `m3-run1-data-frozen`. **Training doesn't start until both are on GitHub.**

### Task 7: Training, loading and evaluation logic (`# M3-PURE: training`, `# M3-PURE: evaluation`)

**Files:** Modify the notebook (`training` after the `D3.4 ·` heading, `evaluation` after the `✏️ D3.5` heading). Test: `tests/test_module3.py`.

**Interfaces:**
- `training` produces:
  - `run_config(name, learning_rate, epochs=3, data_sha256=None) -> dict`: every §5 setting plus the hash of the frozen split
  - `config_diff(a, b) -> set[str]`: differing keys, ignoring `name` and `output_dir`
  - `sft_rows(rows) -> list[dict]`: `{"prompt": analyst_messages(input), "completion": [{"role": "assistant", "content": output}]}`
  - `needs_more_epochs(format_rate, eval_losses) -> bool`: rate below 0.80, or the last epoch lowered loss by more than 5%
  - `resolve_adapter(local_dir, hub_repo, hub_revision, subfolder) -> dict`: local, then the pinned Hub revision, else `FileNotFoundError`. A Hub repo without a revision raises `ValueError`.
- `evaluation` produces:
  - `arm_report(outputs, rows, count_qwen) -> dict`: format rate; counts of invented citations, unsupported numbers and severity mismatches; "cause not determined" rate for covered and uncovered rows
  - `assign_ab(ids, seed=42) -> dict[str, "A" | "B"]`: where the tuned report goes, balanced to within one
  - `content_request(input, reference, report)`, `pair_request(input, a, b)`: full request dictionaries
  - `parse_content(text) -> dict | None` (`score` 1–5, `unsupported_claims`, `reason`); `parse_pair(text) -> dict | None` (`verdict` A, B or TIE, `reason`)
  - `pending(jobs, saved) -> list`: jobs without a finished `judged` or `invalid` record; `error` records stay pending
  - `score_content(records_a, records_base) -> dict`: means over IDs valid in both, plus that count
  - `score_pairs(records, mapping) -> dict`: `wins`, `losses`, `ties`, `invalid_judgments`, `valid`, `win_rate` such as `"17/34"`
  - `week3_results(content, pairs, judge_model, protocol) -> dict`: exactly the 9 GIVEN keys

- [ ] **Step 1:** Write the tests:
```python
def test_ablation_changes_only_learning_rate():
    assert config_diff(run_config("A", 2e-4), run_config("B", 1e-4)) == {"learning_rate"}
def test_precision_is_fp16_only():                # fp16 True, bf16 False, compute dtype "float16"; no cell marked M3 reads BF16_OK
def test_needs_more_epochs():                     # (0.79, flat) True; (0.80, [1.0, .8, .77]) False; (0.95, [1.0, .9, .80]) True
def test_resolve_adapter_never_trains():          # nothing found -> FileNotFoundError; repo without revision -> ValueError
def test_sft_rows_use_the_serving_prompt():       # prompt equals analyst_messages(row["input"])
def test_ab_assignment_balanced_and_repeatable(): # 35 ids -> 17/18; same seed same mapping; not simply alternating
def test_pair_prompt_is_blind():                  # no "tuned", "base", "reference" or adapter name; says to ignore layout
def test_content_prompt_hides_arm()
def test_parse_rejects_bad_output():              # non-JSON, score 0 and 6, True as score, verdict "C", extra key -> None
def test_pair_scoring():                          # mapping flips A/B; 2 wins, 1 loss, 1 tie, 1 invalid -> win_rate "2/4", invalid_judgments 1
def test_content_uses_rows_valid_in_both()
def test_judge_resume_skips_finished():           # judged + invalid + error saved -> only the error and the missing job are pending
def test_week3_results_exact_keys_and_no_none()   # zero invalid judgments is 0, not None
```
- [ ] **Step 2:** Run them. Expect `KeyError: 'training'`.
- [ ] **Step 3:** Implement both cells with the §6 score table in the content prompt. The score schema is an integer enum of 1–5.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(D3.4-D3.5): training configuration, adapter loading and evaluation logic`.

### Task 8: Colab cells

**Files:** Modify the notebook. Test: `tests/test_module3.py`.

**Cells, in order:**

| Where | Cell | What it does |
|---|---|---|
| After setup | M3 memory | Deletes `vlm` if present and prints free GPU memory. Never loads the Module 2 generator. |
| Under `D3.4 ·` | Train function | `load_base()`: NF4, double quantization, compute type `DTYPE`, `prepare_model_for_kbit_training`. `train_run(config, out_dir, max_steps=-1)`: refuses an existing `out_dir`; asserts no row over 1,536 tokens; builds `SFTTrainer`; converts trainable weights to float32 and asserts it; prints one example's counted tokens; trains; saves adapter, tokenizer, `manifest.json` and loss history. |
| | Smoke run | Two steps into a temporary folder, only when `TRAIN_MODE == "train"`. |
| `D3.4` workspace | Train or load | Trains run A only when `TRAIN_MODE == "train"`; otherwise `resolve_adapter`, then load. Prints base and adapter identities. Sets `eval()` and `use_cache=True`. Defines `generate_report(user_text)` (greedy, 350 new tokens) and `analyst_report(defect_note, evidence)`, which uses run A. |
| | Validation and reload | Saves run A's validation reports and the `needs_more_epochs` result. In a fresh session, regenerates one and compares it. |
| | Publish | `PUBLISH_ADAPTERS = False`. When Brandon turns it on: creates the public repo, uploads both folders and the model card, prints the commit SHA. Token from Colab Secret `HF_TOKEN`. |
| Under `✏️ D3.7` | Prediction (markdown) | §7's ablation prediction and predicted failure, written before training. |
| `D3.7` workspace | Run B | Same train-or-load switch from a fresh `load_base()`. Asserts `config_diff` is exactly `{"learning_rate"}`. |
| `D3.5` workspace | Generate once | Base inside `disable_adapter()` with an inactive-adapter check, then run A, then run B. Saves `evidence/m3_eval_outputs_v1.json`. |
| | Judge | Four workers, saving after every result to a partial file and resuming with `pending`. Writes `evidence/m3_judge_v1.json` when nothing is pending. |
| Before the GIVEN evaluation | Fill results | Sets `WEEK3_RESULTS` from saved judgments. |
| After it | Compare and probes | Compares regenerated reports with judged ones and runs the 3 probes into `evidence/m3_ood_probes_v1.json`. |

Run B's results sit under D3.7 but need the D3.5 judge cell first, so `load_both()` in the D3.5 workspace loads run B too, and the D3.7 results cell only reads files.

- [ ] **Step 1:** Write the static tests:
```python
def test_float32_cast_follows_trainer_creation()      # in the train cell: index("SFTTrainer(") < index("torch.float32") < index(".train(")
def test_training_only_behind_switch()                # every train_run call sits under TRAIN_MODE == "train"
def test_publish_is_off_by_default()
def test_base_arm_uses_disable_adapter()
def test_no_secret_is_printed_or_saved()              # userdata.get results never reach print, write_json or record_metrics
def test_prediction_comes_before_results()
def test_stage3_cell_order()                          # setup < card < data < training < D3.4 < D3.5 < D3.7 < fill results < GIVEN evaluation
```
- [ ] **Step 2:** Run them. Expect FAIL.
- [ ] **Step 3:** Implement. Check every `SFTConfig` and `SFTTrainer` argument against the pinned 1.17.0 source first. Set `completion_only_loss=True` explicitly, evaluate each epoch, and keep no intermediate checkpoints.
- [ ] **Step 4:** Run the suite and notebook check. Expect PASS. Commit `feat(D3.4-D3.7): Colab training, evaluation and ablation cells`.

### Task 9: ⛳ Run 2 · training (Brandon in Colab)

- [ ] **Step 1:** Claude confirms the freeze tag is on GitHub, then gives Brandon the exact cell list: 2, 4, 6, 12, 16, 18, 29 and 31 by heading, then the Stage 3 cells. Upload the frozen Module 3 files to Drive `RiskLens/evidence/`.
- [ ] **Step 2:** Set `TRAIN_MODE = "train"`. Run the smoke cell. If it runs out of memory, use batch 1 × accumulation 8 for **both** runs. If the number format fails, stop and report.
- [ ] **Step 3:** Train run A, then validation. If `needs_more_epochs` is true, train `v2` with 5 epochs, keep both records, and use 5 for run B.
- [ ] **Step 4:** Train run B. Try the judge on validation rows only, revise its wording if needed, then freeze `evidence/m3_config.json` (configurations, adapter hashes, prompt version, judge prompt hash).
- [ ] **Step 5:** Brandon saves the notebook and evidence back to the branch. Claude checks the manifests and loss history and writes the loss interpretation.
- [ ] **Step 6: ⛳** Ask Brandon to approve, separately: publishing both adapters in a public Hugging Face repo; then the commit, push and tag `m3-run2-config-locked`. Set `HUB_REPO` and `HUB_REVISION`. Check that the repo opens while signed out. The Hugging Face token stays in 1Password and the Colab Secret `HF_TOKEN`.

### Task 10: ⛳ Run 3 · evaluation (Brandon in Colab, fresh session)

- [ ] **Step 1:** `TRAIN_MODE = "load"`, with the local adapter folders moved aside so both load from Hugging Face. Run the reload check.
- [ ] **Step 2:** Generate all three arms **once**, then judge **once**. Resuming after a dropout is allowed; judging a finished row again is not.
- [ ] **Step 3:** Claude drafts the review of 10 judge decisions, and Brandon confirms it → `evidence/m3_judge_review_v1.json` (frozen).
- [ ] **Step 4:** Fill results, run the GIVEN evaluation cell once, then the comparison and probes.
- [ ] **Step 5:** Copy the notebook, evidence and ledger back. Check that `stage1_vlm` and `stage2_rag` are still in the ledger.

### Task 11: Write-ups and submission package

- [ ] **Step 1:** Write the D3.5 limits, the D3.7 comparison table and conclusion (§7), and the Module 3 checklist, using saved numbers only. Show counts beside every percentage.
- [ ] **Step 2:** Add tests that recompute every number in the write-ups from the evidence files.
- [ ] **Step 3:** Write `submissions/module3/SUMMARY.md` on the Module 2 pattern: evidence map by criterion, results, known issues, adapter link and revision.
- [ ] **Step 4:** Run one fresh-context review of the whole branch against the C3 rubric, with C3.2 first. Fix what holds up.
- [ ] **Step 5:** Run the suite and notebook check. Expect PASS. Commit.
- [ ] **Step 6: ⛳** Ask Brandon to approve the final push and tag `m3-submission-1`, and merging to `main` **only once the Module 2 grade is back**. Brandon submits on campus.

# Module 1 RiskLens Inspector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill Stage 1 (D1.1–D1.7) of `capstone_starter.ipynb` so all five C1 criteria can be Met. The plain-Python logic gets local CPU tests, and the GPU evidence comes from three dated Colab runs.

**Architecture:**
- All learner code lives in notebook cells.
- Cells holding plain-Python logic start with `# M1-PURE: <name>`.
- `tests/test_module1.py` executes those cells out of the notebook on CPU. GPU cells are checked only for syntax and structure locally, then run by Brandon on a Colab T4.
- Evidence (`evidence/*.json`, the ledger) is committed to the fork, and each run is tagged.

**Tech Stack:** Python 3.12, nbformat, pytest, Pillow (local); Colab T4 with transformers 5.22 and SmolVLM2-2.2B-Instruct (GIVEN).

**Spec:** `docs/superpowers/specs/2026-11-28-module1-inspector-design.md`. Read it first; section numbers below (§n) refer to it. Rubric wording: `../build-custom-ai-notes/MODULE-1-RUBRIC.md`. Cell map: `../build-custom-ai-notes/MODULE-1-STARTER-MAP.md`.

## Global Constraints

- **Never edit GIVEN cells:** cell 6 (support), `ask_vlm`, `inspect_v0`, `load_mvtec`, the cell-54 scorer, the VLM load in cell 12, or any Stage 2+ cell.
  - Learner cells you may edit: cell 4 (`TEAM`, `GPU_PRICE_PER_H` only) and the D1.1–D1.7 scaffolds.
  - You may insert new cells, but only after cell 30 (the `# STAGE 1` header) and before cell 55 (the checklist/Stage 2 cell).
- **Keep the exact D-label headings:** `D1.1 ·`, `D1.2 ·`, `D1.3 ·`, `✏️ D1.4`, `D1.5 ·`, `✏️ D1.7`, `📊 Evaluation · Stage 1`.
- **Locate cells by heading text, not by index.** Inserting cells shifts indices, and only cell 6's index is pinned (by `tests/test_assessment.py`).
- **Split constants (§2):**
  - GOOD per pool: test 30, dev_scoring 21, dev_exemplars 1, reserve 9; the rest are `unused`.
  - DEFECTIVE per defect type: test 10, dev_scoring 7, dev_exemplars 1; the remainder of each type goes to `reserve`.
  - Defect types: `broken_large`, `broken_small`, `contamination`. Seed is `SEED` (42).
- **Loader call:** `load_mvtec("bottle", n_good=120, n_defective=63)`.
- **Contract:** `{"verdict": "GOOD"|"DEFECTIVE", "defect_type": str|None, "description": str}` plus `raw_reply: str` and `fallback: bool`.
  - Fallback is `verdict="DEFECTIVE"`, `defect_type="unparsed_reply"`. **It is never GOOD.**
- **`max_new_tokens = 160`** for every `inspect()`/ladder call.
- **Resolution sizes:** `[384, 640, 900]`, square resize, 900 = native, no upscaling.
- **Evidence paths:** `evidence/split_v1.json` (GIVEN payload only), `evidence/split_v1_manifest.json`, `evidence/m1_dev_ladder.json`, `evidence/m1_resolution.json`, `evidence/m1_final_config.json`, `evidence/stage1_outputs.json` (GIVEN).
- **`M1_EVIDENCE_MODE`:** `"run"` refuses to overwrite an existing evidence file; `"load"` requires the file to exist and makes no model calls.
- **Local commands:**
  - setup once: `uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements-dev.txt`
  - tests: `.venv/bin/python -m pytest -q`
  - notebook check: `.venv/bin/python scripts/check_notebooks.py`
- **Commits** end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Pushes go to `origin`** (the fork), never `upstream`.

## Review Focus

1. **A reply with braces inside a JSON string** (`"a {chipped} rim"`) must still parse. Test in Task 3: `test_parse_braces_inside_strings`.
2. **Verdict words that aren't exactly GOOD/DEFECTIVE** (`"NOT DEFECTIVE"`, `"Good."`, `"defective "`) must normalize only by case/whitespace. Anything else goes to the fallback, never GOOD. Test in Task 3: `test_parse_verdict_normalization`.
3. **Rebuilding the split in a fresh session** from the same images, in any input order, must reproduce identical pools, which is what keeps cell 54's re-freeze from raising. Test in Task 2: `test_split_is_order_independent`.
4. **`"load"` mode with a missing evidence file** must fail loudly, without silently re-running on GPU. Test in Task 4: `test_evidence_guard_modes`.
5. **A non-string or empty reply** (`None`, `""`) must give the fallback with all three contract keys. Test in Task 3: `test_parse_non_string_and_empty`.

---

### Task 1: Test harness, GIVEN-cell guard and CI exception

**Files:**
- Create: `tests/test_module1.py`, `tests/m1_given_cells.json`
- Modify: `scripts/check_notebooks.py` (output check)

**Interfaces:**
- Produces: `pure_namespace(*names: str) -> dict` in `tests/test_module1.py`. It returns a dict pre-loaded with `vars(risklens_support)`, then `exec`s, in notebook order, every code cell whose first line is `# M1-PURE: <name>` for each requested name. It raises `KeyError(name)` if a marker is missing.
- Produces: `tests/m1_given_cells.json`, a list of the sha256 hashes of every code cell's source at upstream `8840a1d`, *excluding* cell 4 and the learner scaffold cells (the code cells under the D1.1, D1.3, D1.4, D1.5 and D1.7 headings).

- [ ] **Step 1:** Create the local environment (command in Global Constraints). Run the tests and expect the existing tests to PASS.
- [ ] **Step 2:** Generate `tests/m1_given_cells.json` from the untouched notebook with a one-off script (not committed). Record the excluded cell indices in a `"excluded_upstream_indices"` key next to `"hashes"`.
- [ ] **Step 3: Write the tests:**
```python
def test_given_cells_unchanged():
    # every recorded hash appears among current code cells, in the same relative order
def test_stage1_headings_present():
    for h in ["D1.1 ·","D1.2 ·","D1.3 ·","✏️ D1.4","D1.5 ·","✏️ D1.7","📊 Evaluation · Stage 1"]:
        assert any(h in c.source for c in nb.cells if c.cell_type=="markdown")
def test_pure_namespace_missing_marker():
    with pytest.raises(KeyError): pure_namespace("does-not-exist")
```
- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests/test_module1.py -q`. Expect PASS: there are no edits yet, so hashes and headings match, and the missing marker raises.
- [ ] **Step 5:** In `scripts/check_notebooks.py`, skip only the "committed execution output" error when `path.name == "capstone_starter.ipynb"`. All other checks still apply to it. Then run `.venv/bin/python scripts/check_notebooks.py` and expect the line "...clean outputs and local links passed".
- [ ] **Step 6:** Commit: `test: add Module 1 notebook harness and GIVEN-cell guard; allow saved outputs in capstone notebook`.

### Task 2: Split builder (`# M1-PURE: split`) and D1.1 cells

**Files:**
- Modify: `capstone_starter.ipynb`. Insert a new code cell right after the `# STAGE 1` header markdown: the run-setup cell. Replace the D1.1 scaffold code cell with two cells: a `# M1-PURE: split` cell and a D1.1 run cell.
- Test: `tests/test_module1.py`

**Interfaces:**
- Produces (pure):
  - `defect_type_of(image) -> str`: the parent folder name of `image.info["source_path"]`, so `"good"` for GOOD images.
  - `build_split(rows: list[tuple[Image, str]], seed: int) -> dict`. It returns keys `test`, `dev_scoring`, `dev_exemplars`, `reserve`, `unused`, each a list of `(image, label)`, plus `manifest`: a list of `{"image_id","source_path","label","defect_type","pool"}`.
  - Constants `GOOD_QUOTA = {"test":30,"dev_scoring":21,"dev_exemplars":1,"reserve":9}` and `DEFECT_QUOTA_PER_TYPE = {"test":10,"dev_scoring":7,"dev_exemplars":1}`.
- **Allocation algorithm:**
  1. Group the rows by `defect_type_of`.
  2. Sort each group by `source_path`.
  3. Shuffle each group with `random.Random(f"{seed}:{type}")`.
  4. Fill the pools in quota order. Leftover defective images go to `reserve`; leftover GOOD images go to `unused`.
  5. If any group is short of its quota, raise `ValueError`.
  6. Order inside each pool: GOOD first, then the defect types in alphabetical order.
- Produces (run-setup cell, GPU/Colab):
  - `M1_EVIDENCE_MODE = "run"`;
  - a guarded Drive mount that `chdir`s to `/content/drive/MyDrive/RiskLens` when `"google.colab" in sys.modules`;
  - `Path("evidence").mkdir(exist_ok=True)`.
- Produces (D1.1 run cell):
  - globals `split = build_split(load_mvtec("bottle", n_good=120, n_defective=63), SEED)`;
  - `test_images = split["test"]`, `dev_scoring = split["dev_scoring"]`, `dev_exemplars = split["dev_exemplars"]`, `dev_images = dev_scoring + dev_exemplars`;
  - `split_payload = {"seed": SEED, **validate_image_split(test_images, dev_images)}`, then `freeze_record("evidence/split_v1.json", split_payload)` and `freeze_record("evidence/split_v1_manifest.json", split["manifest"])`;
  - print the seed, counts per pool × label × type, and the full test/dev id lists.

- [ ] **Step 1: Write the failing tests.** They use a synthetic fixture: 120 GOOD images plus defective images with 20/22/21 per type. Each is a unique 4×4 RGB image whose `info["source_path"]` looks like `.../images/train/bottle/good/000.png` or `.../images/test/bottle/<type>/000.png`.
```python
def test_split_counts():   # test 30/30 (10 per type), dev_scoring 21/21, exemplars 1 + 3, reserve 9 + (2+4+3), unused 59 GOOD
def test_split_disjoint_and_validates():  # no image_id in two pools; validate_image_split(test, scoring+exemplars) passes
def test_split_is_order_independent():    # build_split(rows) == build_split(reversed(rows)) by image_id per pool; same seed twice identical
def test_split_seed_changes_membership():  # seed 42 vs 43 give different test ids
def test_split_short_group_raises():       # only 15 contamination images -> ValueError
def test_manifest_covers_every_row():      # len(manifest) == len(rows); pools labelled; unused present
```
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_module1.py -k split -q`. Expect FAIL with `KeyError: 'split'`.
- [ ] **Step 3:** Implement the `# M1-PURE: split` cell, the run-setup cell and the D1.1 run cell, as described under Interfaces. Edit the notebook with nbformat from a scratch script, and keep the D1.1 markdown heading. The D1.1 markdown gets an appended disclosure paragraph covering the train/test folder confound and the unused MVTec `test/good` (§2).
- [ ] **Step 4:** Run `.venv/bin/python -m pytest -q && .venv/bin/python scripts/check_notebooks.py`. Expect all PASS, including the GIVEN-cell guard.
- [ ] **Step 5:** Commit: `feat(D1.1): stratified deterministic split builder and freeze cell`.

### Task 3: Parser (`# M1-PURE: parser`)

**Files:**
- Modify: `capstone_starter.ipynb`. Insert a `# M1-PURE: parser` code cell directly after the D1.3 markdown heading.
- Test: `tests/test_module1.py`

**Interfaces:**
- Produces: `parse_inspection(reply) -> dict` with keys `verdict, defect_type, description, raw_reply, fallback`, and the constant `FALLBACK_DEFECT_TYPE = "unparsed_reply"`.
- **Parse rules (§4):**
  1. Strip code fences.
  2. Take the first balanced `{...}`, scanning with string and escape awareness so braces inside JSON strings don't count, then `json.loads` it.
  3. The verdict is `str(v).strip().upper()` and must be `GOOD` or `DEFECTIVE`.
  4. GOOD forces `defect_type=None`. DEFECTIVE with an empty or missing `defect_type` gets `"unspecified"`.
  5. `description` must be a non-empty string after stripping.
  6. Anything else returns the fallback: `DEFECTIVE`, `"unparsed_reply"`, description `"Model reply could not be parsed; route to manual review."`, `fallback=True`.
  7. Always set `raw_reply = reply if isinstance(reply, str) else repr(reply)`.

- [ ] **Step 1: Write the failing tests:**
```python
def test_parse_valid_good():        # '{"verdict":"GOOD","defect_type":"x","description":"Clean rim."}' -> GOOD, defect_type None, fallback False
def test_parse_valid_defective():   # DEFECTIVE keeps defect_type; missing defect_type -> "unspecified"
def test_parse_fenced_and_prose():  # "Sure!\n```json\n{...}\n```\nThanks" parses; two objects -> first wins
def test_parse_braces_inside_strings():  # description 'a {chipped} rim' parses intact
def test_parse_verdict_normalization():  # ' defective ' ok; 'NOT DEFECTIVE', 'Good.', 'BAD' -> fallback
def test_parse_no_defects_prose():   # "No defects found." -> fallback, verdict DEFECTIVE (never GOOD), raw_reply preserved
def test_parse_missing_description(): # empty/absent description -> fallback
def test_parse_non_string_and_empty(): # None and "" -> fallback with all three contract keys present
def test_parse_never_raises():       # fuzz list of 20 malformed strings incl. '{', '}{', '{"verdict":}' -> no exception
```
- [ ] **Step 2:** Run with `-k parse`. Expect FAIL with `KeyError: 'parser'`.
- [ ] **Step 3:** Implement the cell.
- [ ] **Step 4:** Run the full test suite and the notebook check. Expect PASS.
- [ ] **Step 5:** Commit: `feat(D1.3): negation-safe JSON parser with conservative fallback`.

### Task 4: Messages, images and evidence helpers (`# M1-PURE: messages`, `# M1-PURE: evidence`)

**Files:**
- Modify: `capstone_starter.ipynb`.
  - Insert the `messages` cell after the parser cell.
  - Insert the `evidence` cell directly after the `# M1-PURE: split` cell, *above* the D1.1 run cell. The D1.1 and D1.2 probe cells use `evidence_guard`/`to_prediction` in run 1, before any D1.3 cell has executed.
- Test: `tests/test_module1.py`

**Interfaces:**
- **`messages` cell:**
  - `prepare_image(image, size: int|None) -> Image`. It converts to RGB. With `size=None` or `size >= max(image.size)`, it returns an unchanged copy. Otherwise it returns `resize((size, size), Image.LANCZOS)`.
  - `build_messages(query_image, prompt: str, exemplars: list[tuple[Image, str]] = ()) -> list[dict]`. It builds one user turn per exemplar (`[{"type":"image","image":img},{"type":"text","text":prompt}]`), each followed by an assistant turn (`[{"type":"text","text":answer_json}]`), then the final user turn for the query in the same shape.
- **`evidence` cell:**
  - `evidence_guard(path: str, mode: str) -> bool`:
    - `run` + missing → `True`;
    - `run` + exists → raise `FileExistsError`;
    - `load` + exists → `False`;
    - `load` + missing → raise `FileNotFoundError`;
    - any other mode → `ValueError`.
  - `to_prediction(note) -> str` maps like cell 54: GOOD → `"good"`, DEFECTIVE → `"defective"`, anything else → `"invalid"`.
  - `select_rung(summary: dict[str, dict]) -> str` picks the highest `defect_f1`. Ties break on the lowest `fallback_count`, then the lowest `mean_seconds`, then the rung name.

- [ ] **Step 1: Write the failing tests:**
```python
def test_build_messages_zero_shot():   # len 1, user role, image then text
def test_build_messages_few_shot_order(): # 4 exemplars -> 9 turns: (user, assistant)*4 + user; query image is last image; 5 images total
def test_prepare_image_no_upscale():    # 900px image: size 900 and 1024 return 900x900; 384 -> 384x384; mode RGB
def test_evidence_guard_modes():        # all five branches incl. bad mode
def test_to_prediction():               # {"verdict":"GOOD"} good; DEFECTIVE defective; {"verdict":"MAYBE"}/{} invalid
def test_select_rung_tiebreaks():       # equal F1 -> fewer fallbacks wins; then faster
```
- [ ] **Step 2:** Run with `-k "messages or prepare or evidence or prediction or rung"`. Expect FAIL with `KeyError`.
- [ ] **Step 3:** Implement both cells.
- [ ] **Step 4:** Run the full test suite and the notebook check. Expect PASS.
- [ ] **Step 5:** Commit: `feat(D1.3/D1.4): message builder, image prep and evidence-mode helpers`.

### Task 5: GPU cells for runs 1–2 (D1.2 probe, `inspect()`, ladder, resolution, locked config)

**Files:**
- Modify: `capstone_starter.ipynb`

**Interfaces:**
- Consumes: Tasks 2–4 names, plus the GIVEN `processor`, `vlm`, `DTYPE`, `inspection_metrics`, `freeze_record`, `write_json`, `image_id`, `VLM_ID` and `VLM_REVISION`.
- Produces:
  - `ask_vlm_messages(messages, max_new_tokens=160, proc=None) -> tuple[str, int]` returns the reply and the input token count. It mirrors the GIVEN `ask_vlm`: `apply_chat_template`, greedy decoding, decode only the new tokens, with `proc or processor`.
  - `make_inspector(prompt, exemplars=(), size=None, proc=None, max_new_tokens=160) -> Callable[[Image], dict]`. The returned note is `parse_inspection(reply)` plus `n_input_tokens`.
  - `run_dev(inspector, rows) -> dict` with keys `records` (`image_id, truth, defect_type, note, prediction, seconds`, timed with `torch.cuda.synchronize`), `metrics` (`inspection_metrics`), `fallback_count`, `mean_seconds` and `mean_input_tokens`.
  - `PROMPTS = {"r1_contract": ..., "r2_checklist": ..., "r3_fewshot": <r2 text>}` and `EXEMPLAR_ANSWERS = {defect_type_or_good: json_str}`.
  - `inspect(image) -> dict`. On first call it lazily loads `evidence/m1_final_config.json` (through `freeze_record` re-read) and builds its inspector from it. With non-empty `processor_kwargs`, it uses its own `AutoProcessor.from_pretrained(VLM_ID, revision=<locked>, **kwargs)`.
  - `ensure_locked_revision()`. If the config exists and `VLM_REVISION` differs from the locked one, it reloads the global `processor` and `vlm` at the locked revision (same dtype and device map as cell 12) and prints a notice.

- [ ] **Step 1: D1.2 probe cell** (new code cell after the D1.2 markdown intro, before the BUG cells). On the first 6 `dev_scoring` images it records:
  - `inspect_v0` raw replies (call `ask_vlm(img, "Is this defective?", max_new_tokens=30)` directly, so the raw text is visible);
  - `ask_vlm(img, "Describe any defects you see on this bottle.", 60)`;
  - the v0 rule `"DEFECTIVE" if "DEFECT" in r.upper() else "GOOD"` applied to both, alongside the truth.

  Also show the one-line code demo on the literal `"No defects found."` (§11). Mode-guarded: save to `evidence/m1_d12_probe.json`, and in load mode display it. Leave the three BUG markdown cells as placeholders; they're filled in Task 7.
- [ ] **Step 2: D1.3 cells.** In the code cell at the D1.3 scaffold, write `ask_vlm_messages`, `make_inspector`, `ensure_locked_revision` and `inspect` (delete the `NotImplementedError`). Write the markdown for the domain-prompt rationale and the VLM justification (§4), sourced from the S4 model-card notes in `../build-custom-ai-notes/MODULE-1-S4-VLM-HUGGINGFACE.md`. Call `ensure_locked_revision()` at the end of the cell.
- [ ] **Step 3: D1.4 cells.**
  - The ladder cell defines `PROMPTS` and `EXEMPLAR_ANSWERS` (exemplar images come from `dev_exemplars`, keyed by `defect_type_of`).
  - Under `evidence_guard("evidence/m1_dev_ladder.json", M1_EVIDENCE_MODE)`, it runs each rung through `run_dev(make_inspector(...), dev_scoring)` and saves `{rung: {prompt, metrics, fallback_count, mean_seconds, mean_input_tokens, records}}`.
  - Either way it prints the table (rung, accuracy, P, R, F1, fallbacks, s/img, tokens) and the rung-3 / rung-2 token ratio.
  - Replace the scaffold's `dev_accuracy` stub with a version that scores `dev_scoring` only.
  - Add markdown placeholders for each rung's "what changed and why" (filled in Task 8) and `CHOSEN_RUNG = select_rung(...)`.
- [ ] **Step 4: D1.7 cells.**
  - Print `processor.image_processor` (its full config) and, for one dev image at each size in `[384, 640, 900]`, the `input_ids` length.
  - **Sweep A:** sizes `[384, 640, 900]` with `CHOSEN_RUNG` on `dev_scoring`.
  - **Sweep B** (always run; §6, §11): processor `size={"longest_edge": L}` for `L` in the sorted unique values of `{T, 2*T, default}`, where `T = image_processor.max_image_size["longest_edge"]` and `default = image_processor.size["longest_edge"]`. If either key is missing, print the reason and skip. Use a separate processor instance, never the global one.
  - Save both sweeps to `evidence/m1_resolution.json` under the evidence guard.
  - Print the table (setting, accuracy, F1, s/img, image tokens) with the GPU, dtype and `max_new_tokens` stated.
  - Add markdown placeholders for the recommendation sentence and the processor explanation.
- [ ] **Step 5: Locked-config cell** (new, directly before `📊 Evaluation · Stage 1`):
  - `CHOSEN_SIZE = None` and `CHOSEN_PROCESSOR_KWARGS = {}`. These are literals, filled in Task 8; while `CHOSEN_SIZE is None` the cell raises `NotImplementedError("Set after reviewing D1.7")`.
  - `freeze_record("evidence/m1_final_config.json", {...})` with:
    - `rung` and `prompt`;
    - `exemplar_ids` (image_id list when rung 3, else `[]`);
    - `max_new_tokens`, `size`, `processor_kwargs`;
    - `vlm_id` and `vlm_revision` (the locked one: on first freeze the current `VLM_REVISION`, and afterwards whatever the file holds);
    - `fallback_policy` (one line);
    - `split_sha256 = stable_hash(split_payload)`.
- [ ] **Step 6:** Set `GPU_PRICE_PER_H` in cell 4 to the current Google Cloud on-demand T4 price, with a comment giving the source URL and date (look it up when executing; this is the only edit to cell 4). Leave `TEAM` for Brandon.
- [ ] **Step 7:** Run `.venv/bin/python -m pytest -q && .venv/bin/python scripts/check_notebooks.py`. Expect PASS. GPU cells are only syntax-checked here, and the GIVEN guard proves nothing GIVEN changed.
- [ ] **Step 8:** Commit: `feat(D1.2–D1.7): probe, inspector, ladder, resolution sweeps and locked-config cells`. Push to `origin main`.

### Task 6: ⛳ Brandon checkpoint · Run 1 (freeze)

- [ ] **Step 1 (Brandon):**
  1. Open the fork's notebook in Colab on a GPU runtime and set `TEAM`.
  2. Run setup (restart if asked), then the Section 0 cells, then Stage 1 through the D1.2 probe cell, in `"run"` mode.
  3. Authorize the Drive mount when Colab prompts.
  4. Don't run any cell below the probe.
- [ ] **Step 2 (Brandon):** "File → Save a copy in GitHub" to `darwinz/Building-Custom-AI-Capstone` `main`, or download the `.ipynb`. Download `evidence/` from Drive.
- [ ] **Step 3 (Claude):**
  1. Copy the evidence into the repo and check the printed counts against the Global Constraints.
  2. Confirm `split_v1.json` matches the printed ids.
  3. Commit with the message `run1: split frozen before any prompt iteration (test images not yet scored)`.
  4. Tag `m1-run1-split-frozen` and push the commit and the tag.

### Task 7: D1.2 diagnoses from real run-1 output

- [ ] **Step 1:** Fill BUG-1/2/3 markdown cells (§3) using the quoted replies from `evidence/m1_d12_probe.json`.
  - Format: symptom → root cause (quote the code line) → fix (name the `inspect()` mechanism).
  - BUG-1 also states the recall-inflation consequence.
  - If no real negation flip occurred, use the labeled probe/code demo per §11.
- [ ] **Step 2:** Run the tests and the notebook check. Expect PASS. Commit: `docs(D1.2): bug diagnoses from run-1 evidence`. Push.

### Task 8: ⛳ Brandon checkpoint · Run 2 (dev) and config lock

- [ ] **Step 1 (Brandon):** run everything through D1.7 in `"run"` mode; the probe cell is in `"load"` mode, since its file exists. Save the notebook and evidence back as in Task 6.
- [ ] **Step 2 (Claude):** commit the evidence. Using the saved numbers:
  - fill each rung's "what changed and why" and the one-line conclusion;
  - fill the D1.7 recommendation sentence and the processor explanation (what the printed token counts show);
  - set `CHOSEN_SIZE` and `CHOSEN_PROCESSOR_KWARGS`.

  Then run the tests and the notebook check, and commit with `run2: dev ladder and resolution evidence; final config chosen (test set not yet scored)`.
- [ ] **Step 3 (Brandon):** run the locked-config cell once, to create `m1_final_config.json`, and return the file.
- [ ] **Step 4 (Claude):** commit it, tag `m1-run2-config-locked` and push. Change `M1_EVIDENCE_MODE` to `"load"` in the run-setup cell, commit and push.

### Task 9: ⛳ Brandon checkpoint · Run 3 (final) and D1.5

- [ ] **Step 1 (Brandon):** in a fresh runtime, Run all in `"load"` mode. Execution stops at D2.1's `NotImplementedError`, which is expected. `📊 Evaluation · Stage 1` runs once. Save the notebook, `evidence/stage1_outputs.json`, `capstone_metrics.json` and `capstone_metrics_history.jsonl` back.
- [ ] **Step 2 (Claude):** commit them with the message `run3: single final test evaluation`.
  - If `Improved defect F1: False`, stop and report to Brandon. Do not tune against test (anti-goal); the next step is a new evaluation version, decided together.
- [ ] **Step 3 (Claude):** D1.5 code cell, display-only and reading `stage1_outputs.json`:
  - shows every final-run error (image looked up by `image_id` through the manifest, plus truth, prediction, raw reply and defect type);
  - if there are fewer than 3 errors, adds `BORDERLINE`-labeled cases: fallback records first, then the shortest descriptions.

  The markdown gives a hypothesis per case, baseline vs final F1, both confusion matrices, the recall-inflation explanation, invalid and fallback counts, s/img and cost per 1,000. Brandon re-runs only this cell (load mode) and returns the notebook, then Claude commits.
- [ ] **Step 4 (Claude):** write `submissions/module1/SUMMARY.md`:
  - a ≤200-word completion summary;
  - known issues: the folder confound, unused `test/good`, the CI exception, `freeze_record` timestamps being local, and any test exposure (expected: none);
  - the snapshot tags.

  Tick the cell-55 checklist in the notebook markdown. Run the tests and the notebook check, commit, tag `m1-submission-1` and push.
- [ ] **Step 5 (Brandon):** submit `https://github.com/darwinz/Building-Custom-AI-Capstone` on the campus Module 1 submission page.

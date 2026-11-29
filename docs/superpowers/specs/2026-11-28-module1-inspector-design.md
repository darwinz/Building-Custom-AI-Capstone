# Module 1 · RiskLens visual inspector: design

Date: 2026-11-28 · Status: final draft, awaiting Brandon's approval · Repo: fork `darwinz/Building-Custom-AI-Capstone`

## Intent

Complete the Module 1 milestone of the RiskLens capstone (competency C1, evidence D1.1–D1.7) so that all five criteria C1.1–C1.5 are **Met** on the first submission. C1.1 (frozen split) is MUST PASS and is reviewed first.

**Who does what:** Claude drafts all code and write-up cells. Brandon reviews them, learns from them, and runs them on a Colab T4. Brandon has to be able to explain every choice later in the Module 5 walkthrough and defense, so each choice is written down in the notebook with its reason, not just implemented.

Reference material (in the notes folder, `../build-custom-ai-notes/`): `MODULE-1-RUBRIC.md` (criteria verbatim), `MODULE-1-STARTER-MAP.md` (where each D lives in `capstone_starter.ipynb`), `MODULE-1-S5-PROMPTING-EVALUATION.md` and `MODULE-1-S6-PROJECT.md` (course workflow and reviewer checks). In this repo, `RUBRICS.md`, `docs/CONTRACTS.md`, `docs/SUBMISSION.md` and `docs/COLAB.md` are authoritative.

## Goals

1. Fill D1.1–D1.7 inside `capstone_starter.ipynb`, the one continuing notebook. Keep every GIVEN cell and D label unchanged.
2. `inspect(image)` follows the contract `{"verdict": "GOOD"|"DEFECTIVE", "defect_type": str|None, "description": str}`, fixes the three planted bugs, and never raises on a malformed model reply.
3. Final defect F1 beats `inspect_v0` on the frozen test set, scored once, by the GIVEN D1.6 cell.
4. Evidence chronology a reviewer can verify: three dated runs, each committed to the fork before the next run starts.
5. Plain-Python logic gets local CPU tests that read the code directly out of the notebook (approach B).
6. The output carries forward to Module 2: the final prompt, image size, processor settings, model revision and saved test outputs are kept together, and `description` is useful retrieval text.

## Non-goals

- Fine-tuning or training anything; that is Module 3.
- Switching away from SmolVLM2-2.2B-Instruct. It is the GIVEN resident VLM, and D1.3 asks us to *justify* the choice, not to shop for a better one. A model comparison is out of scope.
- Optional extensions, which earn no credit.
- Modules 2–5 cells. Run all is expected to stop at the D2.1 `NotImplementedError`, and that is fine.

## Anti-goals (failure even if F1 improves)

- Any test-set exposure before the prompt and image size are locked. If it happens, disclose it and version the split as `split_v2`; never hide it.
- A parse failure that silently becomes GOOD.
- Invented errors in D1.5, or numbers that the saved outputs don't back up.
- Editing `inspect_v0`, `ask_vlm`, the support cell (cell 6, which `tests/test_assessment.py` checks against `risklens_support.py`), or the D1.6 scorer.
- Code living outside the notebook. The saved notebook has to run standalone (starter rule).

## Constraints

- **Hardware:** Colab GPU runtime, with a T4 as the target. A T4 has no bf16, so `DTYPE` is fp16. The notebook refuses to run without CUDA, so Claude cannot produce evidence locally.
- **Data:** MVTec AD bottle through GIVEN `load_mvtec`.
  - GOOD comes from `train/good` (209 images) and DEFECTIVE from `test/{broken_large 20, broken_small 22, contamination 21}`, so 63 defective images at most. Images are 900×900.
  - The loader sorts paths and takes the first N. These counts are from the dataset's published layout; the run-1 cell prints the actual counts.
- **Freezing:**
  - `freeze_record` creates the file once and later verifies identical content.
  - The D1.6 cell re-freezes `{"seed": SEED, **validate_image_split(test_images, dev_images)}`, so the D1.1 payload must be exactly that, rebuilt deterministically in every session.
  - `evidence/split_v1.json` must survive between Colab sessions; otherwise run 3 recreates it with a new timestamp.
- **Scorer semantics** (cell 54): any verdict other than `GOOD`/`DEFECTIVE`, or any exception, is scored `invalid`. That counts as an FN on a defective image and is wrong for accuracy.
- **`ask_vlm`** is single-image and has no system turn.
- **CI:** the fork's GitHub Actions are enabled. `scripts/check_notebooks.py` fails on any committed cell output, but the submission needs saved outputs.
- **`docs/COLAB.md`:** don't commit model weights, tokens or customer data. The evidence JSON (image hashes, metrics, model replies) is small and contains none of these.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Fill notebook cells only | Fastest to draft. Parser or split bugs only show up in Colab, possibly after the split is frozen, which wastes GPU time and risks a messy rerun. | Rejected |
| **B** | **Notebook cells plus local CPU tests that extract the plain-Python cells from the notebook** | One copy of the code, in the cells the reviewer reads. The riskiest logic (parser/fallback, split builder, few-shot message builder) is tested before any GPU time is spent, and the tests double as worked examples for learning. Small extra harness. | **Chosen by Brandon** |
| C | Separate `risklens_m1.py` module imported by the notebook | Cleanest code, but it breaks the "saved notebook runs standalone" rule, and reviewers would have to read outside the notebook. | Rejected |

## Design

### 1. Run plan and chronology (C1.1 / C1.3 / C1.4)

| Run | Notebook cells executed | Produces | Commit and tag after |
|---|---|---|---|
| **Run 1: freeze** | Setup → D1.1 → demo of `inspect_v0` on dev/reserved images only (D1.2 symptoms) | `evidence/split_v1.json`, printed seed, ids and counts, baseline symptom outputs | `m1-run1-split-frozen` |
| **Run 2: dev** | D1.3 `inspect()` → D1.4 ladder (≥3 rungs) → D1.7 resolution sweep, all on dev | `evidence/m1_dev_ladder.json`, `evidence/m1_resolution.json`, the locked `evidence/m1_final_config.json` (frozen with `freeze_record`) | `m1-run2-config-locked` |
| **Run 3: final** | D1.6 evaluation cell, once → D1.5 analysis | `evidence/stage1_outputs.json`, `capstone_metrics.json` plus history, D1.5 figures | `m1-submission-1` |

- **Persistence:** run 1 mounts Google Drive (Brandon authorizes it in Colab) and `chdir`s into a `RiskLens/` folder there, so `evidence/` and the ledger survive between sessions.
- **Getting the notebook into the fork:** after each run, Brandon saves the executed notebook into the fork with Colab's "File → Save a copy in GitHub" (or downloads it) and copies `evidence/` and the ledger files in. Claude then commits, tags and pushes.
- **Version history:** the tags plus GitHub's push record are the dated evidence. Each commit message states what was and was not yet seen.
- **Test exposure:** no cell before run 3 touches `test_images`, apart from building and hashing them in D1.1.
- **Baseline symptoms:** the D1.2 demonstration of `inspect_v0` uses dev images only.

### 2. Split (D1.1)

- **Loading:** load all images with `load_mvtec("bottle", n_good=120, n_defective=63)`. 120 GOOD covers the budget below; the loader takes the first N sorted, which is fine because every GOOD image is the same class. Defect type comes from the parent folder of `image.info["source_path"]`.
- **Shuffling:** a seeded shuffle (`random.Random(SEED)`) within each stratum, then the allocation below.
- **Allocation (stratified by defect type):**

| Pool | GOOD | DEFECTIVE | Purpose |
|---|---|---|---|
| **test** | 30 | 30 (10 per type) | Frozen final evaluation, scored once. Above the 20-per-class minimum, for a steadier F1. |
| **dev, scoring** | 21 | 21 (7 per type) | Every ladder rung and every resolution, on the same images |
| **dev, exemplars** | 1 | 3 (1 per type) | Few-shot examples only; never scored |
| **reserve** | 9 | 9 (the remainder: 63 − 30 − 21 − 3) | Demonstration images for Module 5, outside frozen evaluation |

- **What the GIVEN check receives:** `dev_images` = scoring + exemplars, so `validate_image_split` covers the full dev pool. The ladder scores on `dev_scoring` only (the course's exemplar-exclusion rule).
- **What gets frozen:** `split_v1.json` holds exactly the GIVEN payload. A separate `evidence/split_v1_manifest.json`, also frozen, maps each pixel hash to its source path, defect type and pool, including exemplars and reserve.
- **Printed output:** seed, counts per pool, class and type, and membership ids.
- **Disclosed in the cell markdown:**
  - the train/test folder confound (GOOD comes only from `train`);
  - MVTec `test/good` is unused because the GIVEN loader skips it.

### 3. Bug diagnoses (D1.2)

Each BUG cell follows the pattern symptom (real dev input and output from run 1) → root cause (the code line) → fix (what `inspect()` does instead).

- **BUG-1, negation-unsafe parser:** "No defects found." matches `"DEFECT" in reply.upper()` and becomes DEFECTIVE. This is also the source of the **baseline recall inflation** that C1.4 asks us to explain: over-predicting DEFECTIVE pushes recall up and precision down.
- **BUG-2, context-free prompt:** "Is this defective?" has no role, no checklist and no rule about glare.
- **BUG-3, empty contract:** `defect_type` and `description` are never filled, so Module 2 has no retrieval text.

### 4. `inspect()` (D1.3)

- **Prompt:** a domain prompt in the text turn (inspector role, bottle defect checklist, glare/reflection rule). It asks for **JSON only**:
  ```json
  {"verdict": "GOOD|DEFECTIVE", "defect_type": "<short label or null>", "description": "<one or two sentences: what, where, how severe>"}
  ```
- **Parser** (`parse_inspection(reply) -> dict`, a plain-Python cell under test):
  1. Strip code fences, then extract the first balanced `{…}` and `json.loads` it.
  2. Normalize the verdict (case and whitespace) and accept only GOOD or DEFECTIVE.
  3. GOOD forces `defect_type=None`. DEFECTIVE needs a non-empty `defect_type`; a missing one becomes `"unspecified"`.
  4. A non-empty `description` is required, otherwise the reply counts as malformed.
- **Fallback** (documented; Claude's call):
  - A malformed reply returns `verdict="DEFECTIVE"`, `defect_type="unparsed_reply"` and a description saying manual review is required.
  - It also returns `raw_reply` and `fallback=True`. Extra keys are allowed; the three contract keys are always present.
  - Why DEFECTIVE: in quality inspection a false alarm sends a part to a human, which is cheaper than shipping a defect. It is never GOOD. The fallback rate is reported in D1.4 and D1.6 so its effect on F1 is visible.
- **Every return includes `raw_reply`.** `inspect()` does not catch infrastructure errors such as CUDA OOM or model-load failures; the scorer records them as `invalid`, so they stay visible.
- **Generation:** greedy, `max_new_tokens=160`, so the JSON isn't cut off; the ladder records the exact value.
- **VLM justification (markdown):** use the S4 model-card evidence. Mention its size (fits a T4 alongside the ≤1.5B Analyst later), the image-text chat template, the license, its stated limits, and that its claims still have to be measured on RiskLens.

### 5. Prompt ladder (D1.4)

All rungs run on the same 42 `dev_scoring` images with the same parser.

- **For each rung, record:**
  - the prompt text;
  - dev accuracy plus defect P/R/F1, via the GIVEN `inspection_metrics`;
  - the fallback count and mean seconds per image;
  - the input token count;
  - the reason for the change.
- **Saving:** per-image records go to `evidence/m1_dev_ladder.json`.

| Rung | Change | Why |
|---|---|---|
| 1 | Domain role + JSON contract (fixes BUG-2/3 and, with the parser, BUG-1) | Smallest correct inspector |
| 2 | Add a visual checklist (cracks/chips/broken rim, contamination/foreign matter) and a glare/reflection rule; one example JSON in the prompt | Target the error types rung 1 shows on dev |
| 3 | **Few-shot:** 4 exemplar images (1 GOOD + 1 per defect type) with their correct JSON, as earlier conversation turns, then the query image | Required attempt; record the token cost per call |

- **Few-shot builder:** `build_messages(query_image, prompt, exemplars) -> messages`, a plain-Python cell under test. It produces one user/assistant pair per exemplar, then the query. A sibling `ask_vlm_messages(messages, max_new_tokens)` mirrors the GIVEN `ask_vlm`; `ask_vlm` itself is not modified.
- **Token-cost observation:** `input_ids` length for rungs 2 and 3, the ratio between them, and seconds per image.
- **Conclusion:** one line naming the rung `inspect()` uses. It's chosen by dev F1, with fallback count and cost as tiebreaks. If few-shot loses, say so; a negative result still counts.

### 6. Resolution budget (D1.7)

- **Check the processor first.** SmolVLM2's processor applies its own resize and tiling (`longest_edge`, image splitting). Shrinking the input may not cut visual tokens if the processor scales it back up. The cell prints the `processor.image_processor` settings and the `input_ids` length for each size, so we can see what actually changes.
- **Sweep:** ≥3 sizes with the chosen prompt on `dev_scoring`.
  - Default sizes are **384, 640 and 900 (native)**, square because MVTec images are square; no upscaling past native.
  - If the token counts show input resizing has no effect, also sweep the processor's resolution setting and report both tables.
- **Timing:** `bench`-style timing with `torch.cuda.synchronize`, one warm-up, all scoring images.
- **Table columns:** size → dev accuracy, defect F1, mean s/image, image tokens.
- **Stated settings:** GPU, dtype and `max_new_tokens`.
- **Recommendation:** one sentence choosing the size from the quality/time trade-off, plus an explanation of what the processor did with the resized inputs.

### 7. Locked config

After the ladder and the sweep, `freeze_record("evidence/m1_final_config.json", …)` stores:
- the rung and full prompt text;
- `max_new_tokens`;
- the image size and processor settings;
- `VLM_ID` and `VLM_REVISION`;
- the fallback policy and the hash of `split_v1`.

`inspect()` reads its settings from this config, so the D1.6 evaluation is provably the locked configuration.

### 8. Evaluation and errors (D1.6 / D1.5)

- **Price:** set `GPU_PRICE_PER_H` in cell 4 to an explicit stated assumption. Claude's call is the current Google Cloud on-demand T4 list price, checked and cited on run day, with a note that Colab's own billing differs.
- **D1.6:** run the GIVEN cell 54 unchanged, once.
- **D1.5:** load `stage1_outputs.json` and show every final-run error with its image, truth, prediction, raw reply and a hypothesis. If there are fewer than three errors, add **clearly labeled** borderline cases: correct but low-margin results, such as a fallback or a vague description, until there are three.
- **Write-up:**
  - baseline vs final F1;
  - both confusion matrices;
  - the recall-inflation explanation;
  - invalid and fallback counts;
  - mean seconds per image and cost per 1,000.

### 9. Local tests (approach B)

- **Marking:** cells under test start with a marker comment, `# M1-PURE: <name>`. Their code is plain Python: `json`, `re`, `random`, PIL; no torch or transformers.
- **Tests:** `tests/test_module1.py` reads `capstone_starter.ipynb` with `nbformat`, executes the marked cells in a namespace pre-loaded with `risklens_support`, and tests:
  - **parser:** valid JSON, fenced JSON, prose around the JSON, "No defects found." without JSON, wrong verdict words, missing fields, an empty reply. Fallback is never GOOD, and the three keys are always present.
  - **split builder:** run on synthetic tiny PIL images with fake paths. Checks deterministic output for a fixed seed, the exact pool counts, stratification by type, no overlap, exemplars inside dev but outside dev_scoring, and that `validate_image_split` passes.
  - **message builder:** checks the turn order, image count and that exemplars come before the query.
- **Running:** `pytest -q` passes locally before every Colab run.

### 10. Repo housekeeping (Claude's calls)

- **CI:** edit `scripts/check_notebooks.py` in the fork so `capstone_starter.ipynb` may carry outputs; every other notebook stays output-free. Otherwise the fork's CI goes red as soon as the executed notebook is committed. The change is noted in the commit message and in known issues.
- **What's committed (decided by Brandon 2026-11-29):** the evidence goes into the public fork.
  - Committed: `evidence/*.json`, `capstone_metrics.json` and its history JSONL, and the D1.5 figures (small PNGs, if saved separately).
  - Not committed: images, weights or tokens.
  - How to read `docs/COLAB.md`'s "don't commit measured personal artifacts into this teaching repository": it applies to the upstream course repo and to personal or customer data. These files contain neither. The fork URL is the submission, so the reviewer gets everything in one place, and dated commits and tags carry the C1.1 chronology.
- **Submission package** (from `docs/SUBMISSION.md`): `submissions/module1/SUMMARY.md` (short completion summary + known issues + snapshot tag) and the fork URL.

### 11. Reviewer-check resolutions (Claude's calls)

- **Re-runs (Run all / run 3).** A new learner variable `M1_EVIDENCE_MODE = "run" | "load"` (pattern from Module 3's `TRAIN_MODE`) sits in the first Stage 1 learner cell.
  - In `"load"` mode, the D1.4 and D1.7 cells read their saved `evidence/m1_*.json` and redisplay the tables without calling the model.
  - In `"run"` mode, they refuse to overwrite an existing file; a new experiment needs a new file name.
  - The config payload is built only from saved evidence, so re-freezing is identical.
  - Runs 1–2 use `"run"`; run 3 and any later Run all use `"load"`.
  - D1.1 and `inspect()` always re-execute (they are cheap and deterministic), which is what cell 54 needs.
- **Model revision drift.** GIVEN cell 12 is not edited. A learner cell after D1.1 handles drift:
  - Once `m1_final_config.json` exists, it compares `VLM_REVISION` with the locked revision. On a mismatch it reloads `processor` and `vlm` at the locked revision, keeping the same dtype and device, and prints that it did so.
  - Dataset drift is caught by the existing split freeze: `freeze_record` raises if the images differ. On that error the plan is to stop and report it, never to re-split silently.
- **Drive mount.** The mount goes in a learner cell at the start of Stage 1, after cell 30, never before cell 6.
  - It is guarded with `if "google.colab" in sys.modules`. Off Colab, it stays in the current directory.
  - It is idempotent (safe to re-run).
- **Processor settings in D1.7.** If a processor setting is chosen, `inspect()` applies it through its own processor instance, loaded at the locked revision with the locked settings. The shared GIVEN `processor` keeps its defaults, so `inspect_v0` is scored as given, and the config's processor field is something the code actually applies, not just a description.
- **BUG-1 symptom.** Run 1 includes a probe cell on dev images that records:
  - `inspect_v0`'s raw replies;
  - a direct `ask_vlm` probe with a descriptive question ("Describe any defects you see"), which tends to produce negated sentences;
  - the v0 parser applied to those real replies.

  The diagnosis cites whichever real reply shows the negation flip. If none does, it shows the probe reply, labeled as a probe, plus a minimal code-level demonstration that "No defects found." → DEFECTIVE. The recall-inflation explanation then rests on the measured baseline confusion matrix in D1.6.
- **`dev_accuracy`.** The cell-48 stub is wrapped so that every rung scores `dev_scoring` only.
- **Unused GOOD images.** The 59 GOOD images loaded but not allocated are listed in the manifest as `unused`.

## Left to the builder

- Exact prompt wording within the rung intents above, and the rung-2 changes once rung-1 errors are known.
- Cell layout inside each D section: how many markdown and code cells, and plotting style.
- Exact test-case inputs.
- Whether D1.7 needs the processor-setting sweep. Decide from run 2's token printout.

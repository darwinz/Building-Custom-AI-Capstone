# Module 3 · RiskLens fine-tuned Analyst: design

Date: 2026-12-20 · Status: **draft, waiting for Brandon's approval** · Repo: fork `darwinz/Building-Custom-AI-Capstone`, branch `module3-analyst` (not `main`, which stays as submitted until the Module 2 grade is back)

## Intent

Complete the Module 3 milestone (competency C3, evidence D3.1–D3.7) so that C3.1–C3.5 are all **Met** on the first submission. **C3.2 (evaluation data separated from training) is MUST PASS and is reviewed first.**

The Analyst turns a defect note plus retrieved evidence into a root cause report. It's a small model (1.5B) trained with QLoRA on reports written by a larger teacher model.

**Who does what:** Claude drafts all code, scenarios, documents and write-up cells. Brandon approves this spec, reads the test reports and a training sample, runs Colab, checks and confirms Claude's reviews, and decides every push, tag and publication. Brandon has to be able to explain each choice in the Module 5 defense, so the notebook states the reason for each one.

Reference: `../build-custom-ai-notes/MODULE-3-RUBRIC.md` (criteria verbatim), `MODULE-3-STARTER-MAP.md` (cell map, helper behavior, pitfalls), `MODULE-3-S2…S4`. In this repo: `RUBRICS.md`, `docs/CONTRACTS.md`, `docs/COLAB.md`, `docs/SUBMISSION.md`.

## Decided by Brandon

1. **Mismatched cases are part of the job.** About 1 in 5 training examples has evidence that doesn't cover the product, and the correct report says so (2026-12-20).
2. **Teacher:** Mistral Small 3.2 (24B), run on Brandon's Mac (2026-12-20).

Everything else below is Claude's proposal.

## Goals

1. At least 150 raw teacher reports (planned: **296**) with recorded provenance, cleaned by steps that actually run and print counts.
2. At least 25 frozen test rows (planned: about **35**) from **products that never appear in training**, committed before training. Maximum train-to-test cosine ≤ 0.90 on the full input.
3. A completed QLoRA run on a Colab T4, with an adapter that reloads in a fresh session and that the grader can open.
4. Genuinely untuned base vs. tuned on the same rows: format, 1–5 content score, blind randomized A/B.
5. One ablation (learning rate) with a second trained adapter.
6. An honest conclusion, whichever way the results go.

## Non-goals

- A minimum win rate. The rubric sets none.
- Changing the Module 2 corpus, retriever or any Module 1 or 2 evidence.
- Bottle documents, compression (Module 4) or pipeline integration (Module 5).

## Anti-goals (failure even if scores improve)

- Template text passed off as teacher output, or teacher reports edited by hand. A bad report is rejected, never fixed.
- Test rows removed or replaced after the freeze.
- Any prompt, setting or adapter choice made from test-row results.
- A "base" arm that still has an active adapter.
- A LOAD path that can silently start training.
- Editing the GIVEN evaluation cell (`# D3.6 · Preserve all judge identities…`) or any other GIVEN cell.

## Constraints

- **T4 number format.** A T4 has no native bf16. Cell 31 corrects `DTYPE` to fp16, but `BF16_OK` stays `True`, so it must not be used. Also, TRL 1.17.0's `SFTTrainer` converts adapter weights to bf16 whenever the base is quantized (read in its source), which I expect to clash with fp16 training. See §5.
- **Cell order.** The dataset card cell sits above the generation cell that fills it. Finished cells read from saved files so the notebook loads top to bottom.
- **GIVEN evaluation cell.** It trusts the similarity we declare, regenerates tuned reports through `analyst_report`, and saves neither base outputs nor judgments. Our own cells must compute and save those.
- **Fingerprint test.** `tests/m1_given_cells.json` covers the five Stage 3 workspace cells. Their five entries come off the list when work starts; the evaluation cell's entry stays.
- **Git ignores adapter weights** (`*.safetensors`, `*.bin`).
- **Never Run all.** Never rerun the Module 1 evaluation or the Module 2 gold evaluation, upgrade or judge cells.

## What I measured before writing this (2026-12-20)

A throwaway test used 78 sample notes, the Module 2 corpus and 10 draft product documents, with `bge-small-en-v1.5` at a 0.90 cutoff. Dense search stood in for the real retriever, so these numbers guide the design and aren't evidence.

| Finding | Number | What it changed |
|---|---|---|
| Different notes look like duplicates when they share evidence | With the Module 2 corpus alone, 23 of 34 full inputs survived deduplication; by note text alone, 33 of 34 | Deduplicate on note + report (§3) |
| Same-product pairs are the main cause | 19.3% of same-product pairs exceed 0.90, vs. 1.75% across products | Hold out whole products |
| Holding out products keeps more training data | Training rows dropped: 21%, vs. 35% for a random split of the same size | Same |
| The Module 2 corpus rarely explains a defect | Most sample notes retrieved only customer reviews | Add product documents used only in Module 3 (§2) |

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **1** | **Mistral Small 3.2 on the Mac** | Strong, Apache 2.0, and a different family from both student (Qwen) and judge (Claude). Data can be frozen before Colab opens. Needs a 19 GB download and is untested here. | **Chosen by Brandon** |
| 2 | Qwen2.5-7B in Colab | Known to run, but made citation errors in Module 2 and shares the student's family. | Fallback if the trial fails |
| 3 | Claude through the API | Likely the best reports, but the judge would then share the teacher's family. | Rejected |

For the test split: **whole held-out products** (chosen) over a random split, for the reasons measured above and because it tests whether the Analyst handles a product it hasn't seen.

## Design

### 1. Runs and chronology

| Run | What happens | Saved | Tag (with Brandon's OK) |
|---|---|---|---|
| **1: data** (Mac) | Trial → 296 reports → screening → Claude review with human check → dedup → freeze → decontaminate → card | Files in §3 | `m3-run1-data-frozen`, **pushed before any training** |
| **2: training** (Colab) | Short smoke run → train A → reload check → train B → judge trial, all on validation rows only | Adapters, run manifests, loss history, validation outputs, `m3_config.json` (frozen) | `m3-run2-config-locked` |
| **3: evaluation** (Colab, fresh session) | Load adapters → generate test reports once → judge once → Claude review with human check → GIVEN evaluation cell → failure probes | §6–§7 files, ledger | `m3-submission-1` |

`M3_EVIDENCE_MODE = "run" | "load"` works as in Module 2: "run" refuses to overwrite, "load" never calls a model except to load the adapter for `analyst_report`. Training has its own switch, `TRAIN_MODE = "train" | "load"`, default `"load"`.

**Training doesn't start until the data-freeze commit and tag are on GitHub.** A local tag's date can be set to anything, so it proves nothing. Brandon approves that push; it goes to the branch, not `main`.

### 2. Inputs

**Products.** 39 in total, each assigned to one split before any report is generated:

| Group | Train | Validation | Test |
|---|---|---|---|
| Covered, from Module 2 (3) | kettle, toaster, blender × 4 notes = 12 | none | none |
| Covered, new and fictional (28) | 22 × 8 = 176 | 2 × 8 = 16 | 4 × 8 = 32 |
| Not covered (8) | 6 × 8 = 48 | 1 × 4 = 4 | bottle × 8 = 8 |

- Total: **296** notes. Uncovered notes are 48 of the 236 for training, or about 1 in 5.
- **Many products with few notes each, on purpose.** Two short documents can explain only a handful of defects. With more notes per product, most would end up "cause not established", and the model could learn to link that answer to the product.
- **Bottles appear only in the test set.** Training teaches "the evidence doesn't cover this" using other uncovered items (a mug, a flashlight, a lunch box and similar). The test then shows whether that habit carries over to the product Module 5 will use.

**Extra product documents (Module 3 only).** Claude writes two short fictional documents for each of the 28 new products: a specification and a service note. Together, each pair must hold at least six usable facts (causes or conditions). They are stored in `evidence/m3_product_docs_v1.json` with `provenance.origin = "authored"` and IDs starting `m3_`. The Module 2 corpus is not changed.

**Separate evidence pools.** Each split searches the 126 Module 2 records plus **only its own products' new documents**. So none of the 56 **new** documents can appear in more than one split, and a test checks their IDs. **This separation doesn't extend to the Module 2 records.** All three splits share them, as Module 5 will, and they include documents about three training products (kettle, toaster, blender) that can turn up as evidence in test rows. The notebook states this and reports how many test rows it affects.

**Notes.** Claude writes all 296 as prose: the Module 1 shape with the **product type in front**, such as `Kettle. cracked_lid: A crack runs from the hinge to the rim; moderate.`

- Module 1's own notes never name the product, and `make_input()` has no field for it, so without this the Analyst couldn't tell whether evidence applies. **Module 5 will have to add "Bottle." the same way**, which is safe because our inspector only handles bottles. One test note is Module 1's real wording: `Bottle. broken_large: A large crack on the rim; severe.`
- Notes give the type only, never a model number. The report may name the model from a matching document.
- About 1 in 5 leaves out the severity word.
- No two notes for a product describe the same part and defect.
- **Uncovered training and validation notes never reuse a bottle test note's defect.** In a throwaway check, reusing the same defects pushed 32 of 48 uncovered training rows over the 0.90 limit; different defects cut that to 6. (A separate reviewer got 38 and 1 with other wording.) This also makes the bottle test harder, because the defects are new as well as the product. A test compares the defect labels.
- The notebook says plainly that Claude wrote the notes and Mistral wrote the reports.

**Case types.** Each covered note is written for one of these cases. The type guides Claude's writing and the review. **The teacher never sees it**, because the student won't either.

| Case | Each new product (8) | Kettle, toaster, blender (4 each) | The report should |
|---|---|---|---|
| Evidence supports a cause | 4 | 2, in either of these two rows | Name it as probable and cite it |
| A condition applies (revision date, misuse exclusion, use limit) | 2 | (counted above) | Keep the condition |
| Covered product, but the cause isn't in the evidence | 2 | 2 | Say the cause isn't established |

**Evidence.** The Module 2 hybrid retriever code, unchanged, searches that split's pool with the note as the query and `k=4`, formatted as `- source: text`. If the full input exceeds bge-small's 512 tokens, the lowest-ranked passage is dropped until it fits, so the similarity check never ignores text. The count of trimmed rows is reported.

**Coverage check, before any report is generated.** A new product's own documents are its two new ones. For the three Module 2 products they are:

- **Kettle:** `spec_kettle`, `auth_parts_catalog`, `auth_service_bulletin_sb07`
- **Toaster:** `spec_toaster`, `auth_parts_catalog`, `auth_service_bulletin_sb07`
- **Blender:** `spec_blender`, `auth_parts_catalog`

`policy_returns` doesn't count on its own, because it explains no defect. Every covered note must end up with at least one of its own product's documents in its evidence, and the first two case types must include the document that holds the key fact. If not, Claude rewords the note and searches again; the rewording is logged. "Covered" therefore always means the evidence is really there.

### 3. Teacher reports and cleaning (D3.1–D3.3)

**Teacher:** `mistralai/Mistral-Small-3.2-24B-Instruct-2506`, as the `Q6_K` file from `unsloth/Mistral-Small-3.2-24B-Instruct-2506-GGUF`, served by llama.cpp on localhost. Temperature 0.15 (Mistral's recommendation), seed 42. The card records the repo revision, file SHA-256 and llama.cpp build.

**Report rules.** Both teacher and student get the same core rules (`ANALYST_RULES`): the seven headings in order; use only the supplied evidence for facts; cite `[source_id]`; describe the cause as probable; say when the evidence doesn't cover the product or establish the cause; customer reviews describe other products; keep the report under 180 words, so it fits the 350-token limit. Severity follows the note's word (minor → LOW, moderate → MEDIUM, severe → HIGH); without one, HIGH means a risk of injury, fire or shock, MEDIUM means it doesn't work properly, LOW means appearance only. The teacher also gets two worked examples about products outside the 39.

**Trial first.** 10 separate scenarios, not part of the 296. It passes if at least 8 pass the automatic checks and Brandon and Claude judge at least 7 usable. Up to two prompt revisions are allowed; after that, switch to approach 2.

**Cleaning, in this order, printing counts at each step:**

1. **Generate** one report per scenario, no retries. Save everything → `n_raw`.
2. **Automatic checks.** Reject if: `format_ok` fails; a cited ID wasn't supplied; a covered-product report has no citation; a number or part code appears that isn't in the input; severity contradicts the note's word; the report exceeds 350 Qwen tokens or was cut off.
3. **Claude review, with a human check.** Claude reads every remaining report and records approve or reject with a reason. Brandon reads all test candidates and 20 random training reports, and confirms. If Brandon rejects more than 2 of the 20, Claude rereads the rest.
4. **Deduplicate** within each split: cosine > 0.90 on **note + report**, keeping the first → `n_after_dedup`.
5. **Freeze the test rows:** every surviving test-product row, with no further selection. If fewer than 25 survive, write more test scenarios before freezing. Validation rows are fixed the same way.
6. **Decontaminate:** drop any training row with cosine > 0.90 to any test or validation row on the **full `make_input()` text**. Drops caused by test rows are counted separately → `n_dropped_decontamination`. Recompute the maximum. The card's `max_train_test_similarity` is **train-to-test only**; train-to-validation is reported separately.
7. If fewer than 100 training rows remain, or uncovered rows fall outside 15–25% of them, write more training scenarios and repeat from step 1 for those only.

**Why two comparisons:** deduplication asks whether two rows teach the same thing, so it looks at what changes. The test screen asks whether the model has seen something like the test input, so it uses the whole input, which is stricter. The notebook states that the screen is a **leakage heuristic, not proof of independence**.

**Expected sizes** (estimate): 296 raw → about 35 test, 18 validation, 120–160 training.

**Saved:** `m3_scenarios_v1.json`, `m3_product_docs_v1.json`, `m3_teacher_raw_v1.json`, `m3_data_review_v1.json`, `m3_cleaning_v1.json` (every removal with its reason and nearest match), `analyst_data_split_v1.json` and `m3_dataset_card_v1.json`, all in `evidence/`. The split and card use `freeze_record`.

### 4. Prompt for both arms

System message: `ANALYST_RULES`. User message: the exact `make_input()` text. **Both arms get the same prompt, including the headings.** A prompt without them would make the base fail format by default and inflate the gain. This way the comparison asks what tuning adds beyond clear instructions.

### 5. Training (D3.4)

| Setting | Run A (the Analyst) |
|---|---|
| Base | `Qwen/Qwen2.5-1.5B-Instruct` at revision `989aa7980e…` (full SHA recorded), 4-bit NF4, double quantization, compute type `DTYPE` (fp16 on a T4; the library default is float32) |
| LoRA | Rank 16, alpha 32, dropout 0.05, the lab's seven projection layers |
| Training | 3 epochs, learning rate 2e-4 with cosine schedule, batch 2 × accumulation 4, seed 42, `paged_adamw_8bit` |
| Length | 1,536 tokens, with a check that **no row is truncated** |
| Loss | Report tokens only, using TRL's prompt/completion format. One example's labels are printed to show this. |
| Checkpoint | The final one, for both runs, so the stopping point isn't a second variable |

- **Number format:** `fp16=True, bf16=False`. After building the trainer and before training, convert trainable weights to float32 and assert it. A two-step smoke run checks this on the real GPU first.
- **GPU memory:** free the Stage 1 image model first. Don't load the Module 2 generator.
- **One allowed change,** from validation rows only: if fewer than 80% of validation reports pass `format_ok`, or validation loss is still falling by more than 5% in the last epoch, retrain run A with 5 epochs as `v2`. Both attempts stay visible, and run B uses the same epoch count.
- **Saved per run:** adapter, tokenizer, manifest (base revision, all settings, data hash, package versions, adapter SHA-256) and loss history. The write-up interprets the loss.
- **Reload:** run 3 starts in a fresh session, loads base and adapter from saved files, prints both identities, and checks one validation report against run 2's.
- **`analyst_report(defect_note, evidence)`** uses run A, greedy decoding and at most 350 new tokens. It looks for the local folder, then the pinned Hugging Face revision, and otherwise raises an error.
- **Hosting:** one public Hugging Face model repo with both adapters, pinned by revision, with a short model card. Brandon approves it before anything is uploaded. Folder names: `analyst-lora-adapter/` (run A, the name Module 4 expects) and `analyst-lora-adapter-lr1e-4/` (run B).

### 6. Evaluation (D3.5–D3.6)

Generate base, run A and run B reports once on the frozen rows, with the same prompt and settings. The base runs inside `with model.disable_adapter():`, and a check confirms the adapter is inactive. Save all outputs to `evidence/m3_eval_outputs_v1.json` **before judging**.

1. **Format:** `format_ok` rate per arm. Also reported per arm: invented citations, numbers not in the input, and severity mismatches.
2. **Content, 1–5:** Claude Sonnet 5.5 with the Module 2 settings. It sees the input, the reference and one report, with no arm label, and is told to ignore layout.

   | Score | Meaning |
   |---|---|
   | 5 | Every claim supported; cause, uncertainty and action fit the evidence |
   | 4 | Minor omission, nothing unsupported |
   | 3 | Usable, but misses a key fact or condition, or has one minor unsupported claim |
   | 2 | A major unsupported claim or wrong cause |
   | 1 | Mostly wrong, invented or empty |

3. **Blind A/B, tuned vs. base:** the same judge sees the input and two reports, **without the reference**, because the reference was written by the teacher the tuned model imitates. It is told to judge content and ignore layout, because format is measured separately. Answers are A, B or TIE. Tuned is A in half the rows, assigned at random with seed 42, and the mapping is saved.

**Counting rules.** A judgment that isn't valid JSON, or is declined, is **invalid**, not a vote. API errors may be retried. `win_rate` = wins ÷ valid pairs, with ties in the denominator, written like `"17/34"`. Content means use rows where both arms have valid scores, with that count stated. The judge runs once on test rows, and raw responses are saved in `evidence/m3_judge_v1.json`. Judge prompts are tried on validation rows first, then locked.

**Claude review, with a human check:** Claude drafts a review of 10 judge decisions (5 content, 5 A/B, chosen by seed), and Brandon confirms it.

**Limits to state:** one judge, run once; possible preference for length or style; tuned reports may be recognizable by style even without labels; the judge is a different family from both models, but still isn't ground truth. **Claude has several roles:** it wrote the notes and product documents, did the first review of the references, and is the judge's model family. Brandon checked all test candidates but only 20 training reports, so errors or preferences Claude shares across those roles could go unnoticed.

**Filling the results:** a cell after D3.5 fills `WEEK3_RESULTS` from the saved judgments. The GIVEN evaluation cell then regenerates run A's reports. We compare them with the judged ones and report any differences.

**Cost:** about 180 judge calls. My estimate is $3–5.

### 7. Ablation and conclusion (D3.7)

- **Run B changes only the learning rate: 1e-4 instead of 2e-4.** It starts from a freshly loaded base. A cell compares the two manifests and fails if anything else differs.
- **Prediction, made before training:** run B will match run A's format rate and score slightly lower on content, because with so few training steps the lower rate learns less.
- Run B gets the same format, content and A/B-vs-base evaluation.
- **Run A is the Analyst whatever the result.** If run B does better, we say so and don't switch, because choosing on test rows would make them part of tuning.
- **The conclusion covers:** what changed, whether tuning is justified over a good prompt, and how reusing the frozen rows for a second comparison weakens them.

**Predicted failure outside the training data:** a note that names a similar but different model, such as a "KT-2100 kettle", when the evidence covers the KT-2000. Every training example with a matching product type treats the document as applying, so the Analyst will probably give the KT-2000's part number and warranty without noticing. Training notes never give a model number, so nothing teaches it to compare them. No training scenario includes this case. After the evaluation we run 3 such probes and report them separately.

### 8. Notebook and tests (Claude's calls)

- Plain-Python cells are marked `# M3-PURE: <name>` and tested locally, as in Module 2. `scripts/m3_data.py` runs those same notebook cells for run 1.
- Tests cover: products and the 56 new documents never cross splits (the shared Module 2 records are excluded by name); the coverage check; scenario counts; every automatic check, with a good and a bad example; dedup and decontamination on small made-up vectors; balanced A/B assignment; counting with ties and invalid judgments; the manifest comparison; LOAD raising when files are missing; stage order.
- The full test suite and `scripts/check_notebooks.py` pass before every commit.
- `submissions/module3/SUMMARY.md` follows the Module 2 pattern.

## Risks

| Risk | Response |
|---|---|
| The teacher invents facts | Automatic number and citation checks, full read-through, fallback teacher |
| The Analyst overuses "cannot be determined" | Report that rate separately for covered and uncovered test rows |
| The base is already good with a clear prompt | Report it. That's a valid finding about whether tuning is justified. |
| Colab runs out of memory | Batch 1 × accumulation 8 for **both** runs |
| About 35 test rows is small | Show counts, not just percentages, and don't claim small differences are real |

## Left to the builder

Exact product names, document and note text, worked examples, judge prompt wording, cell boundaries, and local file handling during run 1.

## Needed from Brandon later

A Hugging Face account and username before run 3, with its token kept in 1Password and Colab Secrets.

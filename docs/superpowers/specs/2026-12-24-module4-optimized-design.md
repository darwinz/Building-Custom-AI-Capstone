# Module 4 · RiskLens optimized Analyst: design

Date: 2026-12-24 · Status: **approved by Brandon 2026-12-24** · Repo: fork `darwinz/Building-Custom-AI-Capstone`, branch `module4-optimized`, cut from `module3-analyst` at ed8ba3c. Not `main`, which stays at the Module 2 submission until that grade is back.

## Intent

Complete the Module 4 milestone (competency C4, evidence D4.1–D4.4) so that C4.1–C4.5 are all **Met** on the first submission. **C4.2 (the quality gate is recorded before the comparison) is MUST PASS and is reviewed first.**

Module 4 compresses the trained Analyst from Module 3 and decides, against a gate fixed in advance, whether a compressed version is good enough to serve. **The use case behind every threshold:** in Module 5 the Analyst shares one T4 GPU with the Stage 1 inspector and the Stage 2 retriever. Its structured report is parsed by the pipeline and read by a person deciding what to do about a product risk. Compression frees memory for the other stages. A broken format breaks the pipeline, and changed content can change a risk recommendation.

**Who does what:** Claude drafts all code, notes and write-ups. Brandon approved the gate, approves this spec, runs Colab, confirms Claude's review of paired reports, and decides every push and tag. Brandon has to explain each choice in the Module 5 defense, so the notebook states the reason for each one.

References: `../build-custom-ai-notes/MODULE-4-RUBRIC.md` (criteria verbatim), `MODULE-4-STARTER-MAP.md` (cell map, GIVEN helpers, pitfalls), `MODULE-4-S5-GATES-ECONOMICS.md`, `MODULE-4-S6-PROJECT.md`. In this repo: `RUBRICS.md`, `docs/COLAB.md`, `docs/SUBMISSION.md`.

## Decided by Brandon

1. **Branch:** a new branch off `module3-analyst` (2026-12-24). Created locally as `module4-optimized`.
2. **The gate, approved 2026-12-24:**
   - **Format:** maximum drop of **3.6 percentage points**. Module 3's Analyst had correct format on 28 of 28 test rows, so one failed row costs 3.57 points. The limit allows one failed row and fails a second one.
   - **Content:** maximum drop of **2.0 points**, where a point is the mean cosine difference multiplied by 100 (the units `quality_gate()` uses).
   - **Arms:** the reference is the Module 3 Analyst. `folded_half` is the control and the memory denominator. The candidates are `folded_int8` and `folded_nf4`.
   - **Intended arm:** `folded_nf4`, with `folded_int8` as the first fallback.
   - **Price:** `GPU_PRICE_PER_H = 0.35`. Source: the Google Cloud Compute Engine on-demand price for one T4 GPU, US regions, checked 2026-12-24. GPU only; excludes the host machine's CPU and memory, storage and idle time. It is an assumption, not a bill.
3. **Hosting:** no folded checkpoint is published. The session folds the model from the pinned base and the pinned adapter, then checks a SHA-256 of the result (2026-12-24).
4. **One Colab session**, after the gate is pushed (2026-12-24).

Everything else below is Claude's proposal.

## Goals

1. A dated gate record (`evidence/gate_v1.json`) committed, tagged and pushed **before any compressed model generates a report**.
2. A technique note (C4.1) that distinguishes the five pairs of ideas the rubric names, identifies the RiskLens bottleneck and justifies the route.
3. Two compressed arms of **our trained Analyst**, plus the reference and the half-precision control, with memory footprints and ratios against half precision.
4. All four arms generate reports for the same 28 frozen test rows, with the same prompt and settings. Each arm gets a format rate and a content proxy, and both candidates get a gate verdict.
5. Measured latency (p50/p95), throughput from actually generated token IDs, and cost per 1,000 reports from mean service time, for all four arms.
6. A decision that follows the gate, with a feasible fallback if the intended arm fails, and a standalone checkpoint saved without calling `analyze_product()`.

## Non-goals

- Distillation, pruning, multi-parent merging or multi-GPU work. The rubric calls these optional.
- Retraining or changing the Module 3 adapter, its data or its evidence.
- Pipeline integration and the GIVEN combined Stage 4 cell (`📊 Evaluation · Stage 4`). Both are Module 5.
- A Claude judge. Module 4 measures content with the cosine proxy plus a paired-report review, so there is no API cost.

## Anti-goals (failure even if the numbers look good)

- Any change to the gate after it is frozen, or a threshold that only appears after results.
- An arm built from the untuned base, or a base with its adapter inactive, presented as a compressed Analyst.
- Different rows, prompt, token limit or decoding settings for different arms.
- A failed candidate labeled ready to ship, or a quality drop hidden behind a smaller footprint.
- Calling the cosine proxy factual correctness, or a notebook p95 a production SLA.
- `max_new_tokens` used as the generated length.
- Editing any GIVEN function or cell, or a stub standing in for the checkpoint.
- Rerunning any Module 1–3 single-run evaluation cell.

## Constraints

- **The reference is already 4-bit.** Module 3 serves run A as an NF4 base (double quantization, float16 compute) plus the LoRA adapter. Its footprint will be close to `folded_nf4`'s, and smaller than `folded_int8`'s. The rubric's ratios use the half-precision footprint as the denominator, so this is reported as it is, not hidden.
- **Folding uses the full-precision base.** The adapter was trained against the NF4 base, but folding adds it to the half-precision weights. So `folded_half` is not numerically identical to the reference, and its quality scores show how much folding alone changes. This is the course's design, and the notebook says so.
- **bitsandbytes quantizes at load time.** The 8-bit and 4-bit arms are loaded from the saved half-precision folded checkpoint with a quantization config. Their files on disk are still half precision, so footprints are **memory in use**, never file size.
- **The embedding model isn't pinned in the notebook.** The setup cell sets `EMBEDDER_REVISION = model_info(EMBEDDER_ID).sha`, which is whatever is current. The gate pins `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, the revision Module 3 recorded, and the content cell refuses to score if the loaded revision differs.
- **T4 number format.** A T4 has no native bf16. Every arm computes in float16, as Module 3 did.
- **GIVEN-cell fingerprints.** `tests/m1_given_cells.json` covers the five Stage 4 workspace code cells. Their entries come off the list when work starts, and their indices join `excluded_upstream_indices`. The `📊 Evaluation · Stage 4` cell's entry stays.
- **`GATE["arm_to_ship"]` is read later.** The GIVEN Stage 4 cell records `selected_arm=GATE["arm_to_ship"]` in Module 5. If the intended arm fails, the frozen gate stays as it is, and the decision record says what is served instead. Module 5 has to deal with that difference deliberately.
- **Never Run all.** Brandon runs cells by heading.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **1** | **One Colab session after the gate push** | The gate pins the base and adapter revisions and the folding recipe. The session builds the folded model, records its hash and footprints, then generates, scores and times all four arms. Simplest; pinned revisions satisfy the gate requirement. | **Chosen by Brandon** |
| 2 | Two sessions | Session 1 records the folded hash, which goes into the gate before it is pushed; session 2 scores. Stronger proof of the exact artifact, but an extra session for proof the pinned revisions already give. | Rejected |
| 3 | Reuse the course lab notebook | Ready-made, but it prompts with a bare user message (Module 3 uses a system prompt) and loads the reference differently, which breaks the Module 3 contract. | Rejected |

## Design

### 1. Runs and chronology

| Step | Where | What happens | Saved | Tag (with Brandon's OK) |
|---|---|---|---|---|
| **1: gate** | Mac | Fill the gate cell; a script runs that same cell and calls `freeze_record` | `evidence/gate_v1.json` | `m4-gate-frozen`, **pushed before Colab opens** |
| **2a: session, GPU part** | Colab T4 | Gate cell re-verifies → fold → load and measure each arm → generate → score | §3–§5 files | none |
| **2b: review pause** | Mac | Claude reads the outputs from the Drive mount and drafts the paired-report review; Brandon confirms; it is saved to Drive | `evidence/m4_review_v1.json` | none |
| **2c: session, after a restart** | Same Colab VM, **Runtime → Restart session** | Setup cells → decision cell → reload check of the chosen arm → checkpoint | §6–§7 files | none |
| **3: write-up** | Mac | Splice the executed cells, technique note, summary | `submissions/module4/SUMMARY.md` | `m4-submission-1` |

- **Why the restart (Claude's call):** the course asks that the chosen artifact reload in a fresh runtime (MODULE-4-S6-PROJECT.md, "Decide, reload, checkpoint"). Restarting the session clears Python memory but keeps the VM and its disk, so the reload check is real, and it's still one Colab session on one machine. The decision and checkpoint cells are `M4-PURE`: they only read evidence, so they also run in any later session if the VM is lost during the review.
- **If the VM is lost before all four arms finish generating (Claude's call):** start over on a new VM as a new versioned run (`*_v2` evidence files). Keep the partial `v1` files as a record of the failed attempt. Arms are never mixed across machines, because latency, throughput and peak memory have to come from the same hardware and library versions. The gate is unchanged: it fixes the protocol, not the session.

- **The gate cell in the notebook is the only source of the gate.** `scripts/m4_gate.py` runs that cell (as `scripts/m3_data.py` does for Module 3) with `GPU_PRICE_PER_H` and `freeze_record` from `risklens_support.py`. In Colab the same cell calls `freeze_record` again: identical values verify the file, and any change raises an error.
- **Nothing compressed generates a report until the gate commit and tag are on GitHub.** A local tag's date can be set to anything, so it proves nothing. The push goes to the branch, not `main`.
- `M4_EVIDENCE_MODE = "run" | "load"` works like Module 3's guard: "run" refuses to overwrite an evidence file, and "load" only reads. `FOLD_MODE = "create" | "load"` follows `docs/COLAB.md`: "create" folds once and refuses to replace an existing folder, and "load" reuses it after checking its hash.
- **Recovery after a kernel restart:** every per-arm result is written as soon as that arm finishes. A restarted session skips arms whose evidence exists and continues with the rest.

### 2. The gate record (D4.1)

The gate cell fills the starter's `GATE` dict and adds keys that make the comparison reproducible. `quality_gate()` reads only the two thresholds, so the extra keys don't affect it.

| Key | Value |
|---|---|
| `max_format_drop_pts` | `3.6` |
| `max_content_drop_pts` | `2.0` |
| `format_units`, `content_units` | Unchanged from the starter: "percentage points", "cosine difference multiplied by 100" |
| `reference` | Module 3 run A: base `Qwen/Qwen2.5-1.5B-Instruct` @ `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` in NF4 with double quantization and float16 compute, plus adapter `darwinz/risklens-analyst-qwen2.5-1.5b-lora` @ `1314c1000791fcd99f4237c019d18a335fe6d394`, subfolder `analyst-lora-adapter`, adapter SHA-256 from the Module 3 manifest |
| `control` | `folded_half`: the adapter folded into the float16 base. Memory denominator; not a compression arm. |
| `candidates` | `["folded_int8", "folded_nf4"]`, with their bitsandbytes settings (int8: `load_in_8bit`; nf4: NF4, double quantization, float16 compute) |
| `fold_recipe` | Load the base in float32 on CPU, apply the adapter, `merge_and_unload()`, cast to float16, save as safetensors |
| `arm_to_ship` | `"folded_nf4"`; fallback order `folded_int8`, then the Module 3 reference |
| `gpu_price_per_h`, `price_source` | `0.35` (from cell 4) and the source text in "Decided by Brandon" |
| `rows` | The 28 test row IDs in order, with the SHA-256 of `evidence/analyst_data_split_v1.json`'s payload |
| `generation` | Prompt `m3_p3` via `analyst_messages()`, greedy, `max_new_tokens=350`, float16 |
| `content_proxy` | `BAAI/bge-small-en-v1.5` @ `5c38ec7c…`, CPU, normalized, no prefix; each report compared with the teacher's reference report for that row; mean over 28 rows |
| `use_case`, `rationale` | The use case from "Intent" and the reasons in "Decided by Brandon", including the one-row arithmetic and why content is stricter than the course's practice value of 5 |
| `decision_rule` | §6 |

### 3. Building the arms (D4.2)

Arms load one at a time. Between arms the cell deletes the model, runs `gc.collect()` and `torch.cuda.empty_cache()`, and resets peak memory statistics. The embedder stays on CPU.

1. **Reference:** loaded by the Module 3 load cell (`# D3.4 · Train or load run A…`) with `TRAIN_MODE="load"`. It checks the manifest and the adapter hash. A check confirms that the run A adapter is active and no other adapter is loaded.
2. **Fold:** the recipe in §2, into `analyst-folded-fp16/` on the Colab disk. The cell records the SHA-256 of every file in the folder, then copies the folder to Drive (`RiskLens/analyst-folded-fp16/`). That copy is a private cache, not a publication. Drive has about 1.9 TB free. **Why the cache (Claude's call):** folding again in a later Colab image (Module 5) isn't guaranteed to produce identical bits, because torch and peft versions change. Loading the cached bytes keeps the hash check strict. If the cache is missing, the code folds again from the pinned inputs and compares hashes. A mismatch stops with an error that names both hashes and the library versions; it is never silently accepted.
3. **`folded_half`, `folded_int8`, `folded_nf4`:** loaded from that folder. For each, the cell checks that no LoRA layers remain, that the weights came from the folded folder, and the parameter dtypes and quantization types.

**Footprint:** `model.get_memory_footprint()` in bytes, reported in MiB. One definition for all four arms. **Ratio** = `folded_half` footprint ÷ arm footprint. Peak allocated memory during generation is reported beside it under its own label, because it includes the KV cache and the activations.

Saved: `evidence/m4_build_v1.json`, with identities, hashes, checks, footprints, ratios, library versions and the GPU name.

### 4. Generation and timing (D4.3 inputs, D4.4)

- **One generation function serves every arm.** It uses `analyst_messages()`, greedy decoding, at most 350 new tokens and float16, and is shaped like Module 3's `generate_report`. Around each call it synchronizes CUDA before and after and times with `time.perf_counter()`. The timed span covers tokenizing, moving inputs to the GPU, generating and decoding; loading and queuing are excluded. It records the new token IDs (prompt length removed, EOS included) and whether the output hit the 350-token limit.
- **Workload:** the 28 frozen test rows in order, once per arm, so that every arm runs the same workload. Before them come **2 warm-up generations** on validation rows, which aren't timed or scored.
- **Throughput:** total new token IDs ÷ total timed seconds, per arm. Per-row tokens per second are reported too. The method is stated in the notebook.
- **Latency:** the GIVEN `latency_summary()` on the 28 timings, labeled as a small-sample description, not an SLA.
- **Cost:** the GIVEN `cost_per_1000(mean_seconds, 0.35, utilization=1.0)`, with **the mean** passed in. The label reads "serial, fully utilized, assumed price; excludes idle capacity, host machine, load time, retrieval and storage". p50 is shown separately and labeled as a latency proxy.
- **Why the GIVEN `bench()` isn't used:** it repeats one input and doesn't count tokens. The notebook says so.
- **The reports also go through a determinism check:** the reference's reports are compared with the `run_a` reports saved in `evidence/m3_eval_outputs_v1.json`. Differences are counted and reported, not hidden; for example, a library version change can change greedy output.

Saved per arm as it finishes, **before any scoring**: `evidence/m4_outputs_v1.json`, with row ID, text, token IDs, counts, seconds, the token-limit flag and the arm identity.

### 5. Quality scoring (D4.3)

- **Format:** the GIVEN `format_ok()` on each report. The rate is unrounded.
- **Content proxy:** cosine similarity between each report's embedding and the teacher's reference report for that row; the arm's score is the mean over 28 rows. The notebook names it as a proxy that doesn't check facts, and notes that the encoder truncates at 512 tokens.
- **Verdicts:** the GIVEN `quality_gate(reference_scores, arm_scores, GATE)` for both candidates. `folded_half` is scored and passed through the same function, but labeled as the control, without a ship verdict.
- **Missing or empty generations count as format failures** and stay in the denominator.
- **Paired-report review:** Claude reads the reference and `folded_nf4` reports side by side for 6 rows chosen by seed 42, plus every row where `format_ok` differs between the two arms. For each, Claude checks product identity, cited sources, severity, uncertainty and the recommended action. Brandon confirms the review. If `folded_nf4` fails and `folded_int8` becomes the choice, `folded_int8` gets the same review.

Saved: `evidence/m4_quality_v1.json` (scores, drops, thresholds, verdicts) and `evidence/m4_review_v1.json`.

### 6. Decision and the shipped-arm contract (D4.3, C4.5)

**Rule, written into the gate before scoring:**

1. If `folded_nf4` passes the gate and the paired-report review finds no change in severity or action that the evidence doesn't support, serve `folded_nf4`.
2. Otherwise, if `folded_int8` passes on the same terms, serve `folded_int8` as a recorded fallback.
3. Otherwise, serve the Module 3 reference, which is evaluated and usable, and report that no compressed arm met the gate. That still meets C4.5 if it's reported honestly.

- The decision goes in its own record, `evidence/m4_decision_v1.json`. It names the chosen arm, links quality, memory and runtime evidence, and lists rejected arms with their reasons. The gate file is never edited.
- **`analyst_report_compressed(defect_note, evidence)`** has the same contract as `analyst_report`. It serves the arm the decision record names and refuses to run if the decision record is missing. If the decision falls back from `arm_to_ship`, the docstring says so. **It builds its own model on first call**, from the Drive cache or the local folder, after the hash check, with the decision's quantization settings. It never reuses an object left in memory from step 2a.
- **Reload check (step 2c):** after the restart, the first call to `analyst_report_compressed` loads the chosen arm fresh. The cell generates a report for one test row, checks `format_ok`, confirms the text matches that row's step 2a report for the same arm, and records the result in `evidence/m4_reload_v1.json`. If the reference is the fallback, the same check runs on the reference loaded through the Module 3 load cell.
- **Latency doesn't decide the outcome.** Lower precision may save memory and still run slower, because bitsandbytes dequantizes on the fly. The note explains this with the measured numbers.

### 7. Technique note (C4.1) and checkpoint

- **Technique note:** a markdown cell beside D4.1–D4.2. It distinguishes data from model parallelism, training-time from inference-time optimization, teacher-output from logit distillation, adapter folding from multi-model merging, and reduced-precision quantization. It names the RiskLens bottleneck: GPU memory when three stages share one T4, not training throughput. It explains why folding plus post-training quantization was chosen over distillation or merging, and the expected trade-offs. It links the selected configurations.
- **Standalone checkpoint** (below `Module 4 standalone checkpoint · required before integration`): a table of the reference, `folded_half` and both candidates with identity, footprint and ratio, unrounded format rate, content proxy, drops, verdict, p50/p95, throughput and cost, plus the decision and fallback. Saved to `evidence/m4_checkpoint_v1.json`, without `analyze_product()`. `record_metrics("stage4_compression", …)` records the headline numbers. The `stage4_ship` key is left for the GIVEN Module 5 cell.

### 8. Notebook and tests (Claude's calls)

- Plain-Python cells are marked `# M4-PURE: <name>` and tested locally, as in Modules 2 and 3.
- Tests cover:
  - the gate cell's payload equals `evidence/gate_v1.json` and holds the approved values;
  - the frozen gate file isn't edited after the freeze commit;
  - the mean-cosine helper on small made-up vectors;
  - the footprint ratio;
  - throughput from token counts, including EOS and the limit flag;
  - cost uses the mean;
  - every branch of the decision rule;
  - `analyst_report_compressed` refusing to run without a decision record;
  - the folded-folder hash check: a match passes, and a mismatch raises an error naming both hashes;
  - the evidence-mode guards;
  - checkpoint table assembly;
  - the determinism-diff count;
  - GIVEN fingerprints still match for everything outside the Stage 4 workspaces.
- The full test suite and `scripts/check_notebooks.py` pass before every commit.
- `submissions/module4/SUMMARY.md` follows the Module 3 pattern: summary of at most 200 words, evidence map by criterion, results, known issues.

## Risks

| Risk | Response |
|---|---|
| `folded_nf4` fails the gate | The rule in §6 is fixed in advance. Report it; fall back. |
| The 8-bit arm is very slow on a T4 | Its 28 generations still run; the time is reported. My estimate for the whole session is about an hour. |
| Reference reports differ from the ones Module 3 saved | Count and report the differences. Module 4 scores its own regenerated reference, so every arm comes from the same session. |
| The folded checkpoint fills the Colab disk | About 3 GB on a disk of roughly 100 GB; fine. |
| 28 rows is a small sample | Show counts beside rates, and say one row is 3.57 format points |
| The test rows were already used in Module 3 | Say so: they serve as a regression check, not a fresh test |

## Left to the builder

Exact cell boundaries, helper names, evidence field names beyond those listed, the wording of the technique note and decision note, and which validation rows serve as warm-ups.

## Needed from Brandon later

- Approval to push the gate commit and the `m4-gate-frozen` tag before the Colab session.
- Confirming the paired-report review.
- Approval to push the submission commit and the `m4-submission-1` tag.

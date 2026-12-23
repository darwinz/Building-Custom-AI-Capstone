# Module 3 · Fine-Tuned Analyst: completion summary

**Snapshot tag:** `m3-submission-1` (earlier tags: `m3-run1-data-frozen`, `m3-run2-config-locked`). Notebook: `capstone_starter.ipynb`, Stage 3, saved with the run-2 (training) and run-3 (evaluation) outputs.

**Adapters:** both are public in one Hugging Face repo, [`darwinz/risklens-analyst-qwen2.5-1.5b-lora`](https://huggingface.co/darwinz/risklens-analyst-qwen2.5-1.5b-lora), revision `1314c1000791fcd99f4237c019d18a335fe6d394`. `analyst-lora-adapter/` is run A, the Analyst; `analyst-lora-adapter-lr1e-4/` is run B, the ablation.

## Summary

A real teacher, Mistral Small 3.2 24B, wrote **363** raw reports for inputs built with `make_input()`. After executed checks, review, dedup and decontamination, **223** kept: 183 / 12 / 28 train, validation and test rows, held out by product. The maximum train/test cosine was 0.873.

Qwen2.5-1.5B-Instruct was QLoRA-tuned for 69 steps; validation loss ended at 0.247. On the frozen test rows the format was right in **28/28** of run A's reports, against **0/28** for the base with its adapters off. Claude Sonnet 5.5 scored content **3.25** against **1.5** (n=28), and run A won blind randomized A/B **27/28** (27 wins, 1 loss, 0 ties, 0 invalid).

Much of the gain is abstaining: run A abstained on 8/8 undocumented rows. On the covered rows, where a product document was retrieved, it scored 2.80 against 1.70, and it still names wrong causes. Run B, at half the learning rate, scored 3.25 and 28/28: no measurable difference. A note naming a neighboring model got that neighbor's documents in 3 of 3 probes.

## Where the evidence is

| Criterion | Evidence |
|---|---|
| C3.1 real, curated data | `evidence/m3_teacher_raw_v1.json` (every teacher call and its settings), `evidence/m3_scenarios_v1.json`, `evidence/m3_product_docs_v1.json`, `evidence/m3_data_review_v1.json`, `evidence/m3_cleaning_v1.json` (every removal and its reason), `evidence/m3_dataset_card_v1.json`; notebook "D3.1 + D3.2 · What the local run produced" |
| C3.2 separated evaluation data (must pass) | `evidence/analyst_data_split_v1.json` and the card, committed in `2793670` and tagged `m3-run1-data-frozen` before training; the screen's method is in the card, and the "heuristic, not proof" statement is in the D3.2 cell and the checklist; "D3.2 · Notes added after the evaluation" gives the removals by split |
| C3.3 trained, reloadable adapter | `evidence/m3_train_analyst-lora-adapter_3ep.json` (configuration, loss history, adapter hash), `evidence/m3_validation_run_a_3ep.json`, `evidence/m3_reload_check_v1.json` (fresh session, loaded from the Hub); notebook "D3.4 · Training result and loss" and the publish cell |
| C3.4 valid base/tuned comparison | `evidence/m3_config.json` (locked before any test row), `evidence/m3_eval_outputs_v1.json` (every report), `evidence/m3_judge_v1.json` (every judgment, raw, with the A/B mapping), `evidence/m3_judge_trial_m3_judge_v1.json` (validation-only trial), `evidence/m3_judge_review_v1.json`, `evidence/stage3_outputs.json`, `capstone_metrics.json`, `capstone_metrics_history.jsonl`; notebook "D3.5 · What the evaluation shows, and its limits" |
| C3.5 ablation and conclusion | `evidence/m3_train_analyst-lora-adapter-lr1e-4_3ep.json`, the prediction cell (written before training), `evidence/m3_ood_inputs_v1.json` (frozen before training), `evidence/m3_ood_probes_v1.json`; notebook "D3.7 · Comparison and conclusion" and "D3.7 · What the out-of-distribution probes showed" |

## Results

| | base | run A, lr 2e-4 | run B, lr 1e-4 |
|---|---|---|---|
| format_ok | 0/28 | 28/28 | 28/28 |
| content 1–5, mean (n=28) | 1.5 | 3.25 | 3.25 |
| blind A/B vs base | | 27/28 | 28/28 |

Run B's validation loss ended at 0.260, higher than run A's at every epoch, but its reports scored the same. Run A stays the Analyst, as decided before training. The judge review drafted by Claude and confirmed by me agrees with 10 of 10 seeded judge decisions.

## Known issues

- **Wrong causes on documented rows.** 8 of 28 run A reports score 2 or lower. Where the documents don't explain the defect, run A abstained in only 2 of 4 rows and invented a cause in the others. Two reports cite a source that isn't in the input; both misspell a space-heater document as `m3_space_heeler_…`.
- **The test set is easier than designed.** Before the freeze, review removed test candidates whose teacher reference failed: 40 → 28, falling mostly on the hardest cases (condition and not-established). No row was removed after the freeze.
- **The base's format failure is about exact headings.** It wrote "Probable Cause" and "Recommended Action" in title case in 21 of 28 reports, and many base reports were cut off at the 350-token limit. The base also labeled every report HIGH.
- **Neighboring models.** All three probes (KT-2100, TS-450, BL-950) got the documented neighbor's parts and intervals, with no mention of the mismatch. Module 5 needs a model-number check before the Analyst.
- **The prediction was half wrong.** I predicted run B would score slightly lower on content; it scored the same. With 28 rows and one judging pass, one row is 3.6 points of win rate, so small differences can't be separated from noise.
- **Judge limits.** One judge, run once. It may prefer style or length, and the tuned headings make the A/B blind to names but not to style. The content score's reference was written by the teacher the tuned model imitates; the A/B leaves it out and agrees.
- **Claude has several roles.** It wrote the notes and product documents, did the first review of the references, drafted the judge review, and is the judge's model family. I checked every test candidate but only 20 training reports. The teacher's reports needed heavy review: 131 were rejected.
- **The frozen rows are reused.** They scored two adapters here and will score Module 4's compressed arms too. Nothing was chosen on them, but a fresh held-out set is needed before any further tuning decision.
- **Order of events.** File and commit timestamps are self-reported. The split was committed and tagged `m3-run1-data-frozen` before training, and `m3-run2-config-locked` was pushed before any test row was generated; GitHub's public event list doesn't show these branch pushes, so the tags' own dates are the record. The outside evidence is the Hugging Face commit `1314c10`: its timestamp, set by the Hub, is 2026-12-22T09:29:07Z, and both adapter manifests in it carry the frozen split's hash, so the split existed before the adapters were published.
- **Saved outputs.** Stage 3 outputs were copied from two executed Colab notebooks (run 2 and run 3) into this one, matching cells by identical code. The run-3 session restarted after the judge cell, so the later cells were rerun from setup and their execution numbers are lower; the cells whose evidence already existed were not run again. The smoke-run and publish cells keep their run-2 output. The training-session output of "Train or load run A" and "Run B" (the Trainer's loss tables) is in the notebook at tag `m3-run2-config-locked` (1cf298a); here those cells show the run-3 load.
- **"Run all" stops on purpose** before the Stage 1 evaluation, so graded Module 1 and 2 evidence cannot be overwritten.
- **The reviews are third-party.** The retrieved reviews are about other brands' appliances, not RiskLens products.

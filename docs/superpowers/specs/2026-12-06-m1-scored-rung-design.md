# Module 1 addendum: score-based verdict rung (r4_scored)

Date: 2026-12-06. Amends `2026-11-28-module1-inspector-design.md`; everything not mentioned here is unchanged.

## Why

The first dev ladder (`evidence/m1_dev_ladder.json`, fp16 on a T4, 42 dev_scoring images) never answered GOOD. The parent plan puts the ladder in run 2; it was actually measured in the run-1 Colab session on 2026-12-07, after the split was frozen (`split_v1.json`, 2026-12-01) and without touching the test pool. The run-1 commit records this.

| rung | distinct replies / 42 | result |
|---|---|---|
| r1_contract | 25 | Python-style single-quoted dicts, so all 42 fell back to DEFECTIVE (3 said GOOD) |
| r2_checklist | 1 | the same reply 42 times: `broken_large`, "A large crack on the rim; severe." |
| r3_fewshot | 2 | copies an exemplar answer; never GOOD |

All three score accuracy 0.500, recall 1.000, F1 0.667: exactly the constant always-DEFECTIVE classifier. Locking that would ship the recall inflation C1.4 asks us to diagnose in the baseline. The model may still rank bottles usefully even though its greedy text collapses; a score-based decision measures that and gives a tunable operating point.

## Goals / non-goals / anti-goals

- **Goal:** one more dev rung whose verdict comes from the model's relative likelihood of GOOD vs DEFECTIVE, with a threshold calibrated on dev only, and an honest, comparable dev estimate.
- **Non-goals:** new prompts, fine-tuning, a different model, touching the test pool.
- **Anti-goals:** rewriting the v1 ladder (it stays as frozen evidence); choosing anything with test images; reporting an in-sample-fitted F1 as if it were comparable to the unfitted rungs.

## Approaches considered

1. **Score-based verdict (chosen).** Teacher-forced likelihood of each verdict label, threshold calibrated on dev.
2. More text-only prompt rungs. Cheapest, but r2/r3 collapsed to 1–2 replies, so prompts alone are unlikely to separate classes.
3. Accept the collapsed ladder and document it. Passes the F1 threshold numerically, but the inspector has the very flaw C1.4 asks us to explain.

## Design

**Rung `r4_scored`.** Same prompt text as r2_checklist, no exemplars, native size. The only change from r2 is how the verdict is decided, so the rung isolates one variable.

**Score (per image).** Build the r2 chat with an assistant turn prefilled with `{"verdict": "`. For each candidate continuation `GOOD"` and `DEFECTIVE"`, run one teacher-forced forward pass and sum the log-probabilities of the candidate's tokens. `score = logP(DEFECTIVE") − logP(GOOD")`. Two forward passes, no sampling. Summing over the candidate's tokens handles any tokenization of the labels; the length bias between labels is a constant that calibration absorbs.

**Verdict.** `DEFECTIVE if score >= threshold else GOOD`.

**Description and defect type.** After the verdict, generate the rest of the reply with the assistant turn prefilled with `{"verdict": "<VERDICT>", ` (greedy, `MAX_NEW_TOKENS`), and parse `prefill + continuation` with the unchanged `parse_inspection`. For r4 the verdict always comes from the score. A malformed continuation keeps the scored verdict and only the text fields fall back: `defect_type` becomes `unparsed_reply` (or `None` if the verdict is GOOD), `description` becomes the fallback description, `fallback=True`, and the raw reply is kept; the fallback count is reported in D1.4 as for every rung. This amends the parent's "never GOOD" fallback rule only for r4, where the verdict is known and only the text is missing; `parse_inspection` itself is unchanged, and `FALLBACK_POLICY` gains one sentence saying this before the lock freezes it. The note also carries `score` and `threshold`.

**Threshold rule (pure, tested).** Candidates are the midpoints between consecutive distinct sorted scores, plus one threshold below the minimum and one above the maximum. Pick the highest defect F1; ties go to higher accuracy, then the candidate closest to 0. Threshold 0 means "pick the label sequence with the higher total likelihood". That is the uncalibrated rule, not a neutral point, because the length bias offsets it; it is used only as a deterministic last tie-break and as the reference for `uncalibrated_metrics`.

**Comparable dev estimate.** Fitting a threshold on the 42 images it is scored on is in-sample. The rung therefore also stores `selection_metrics` from leave-one-out: for each image, the threshold is fitted on the other 41 and applied to it, and the 42 held-out predictions are pooled into one set of metrics (accuracy, precision, recall, defect F1). `select_rung` ranks by `selection_metrics` when present, else `metrics` (the r1–r3 rungs have no fitted parameter, so their two are the same). The table shows both. Dev AUROC and the uncalibrated (threshold 0) metrics are also stored, so the write-up can say how much ranking signal exists.

**Measurement flow.** Pass 1 scores all 42 images. Fit the threshold on those scores and compute LOO and AUROC. Pass 2 runs the full inspector at the fitted threshold through the existing `run_dev`, which gives the usual records, fallbacks, s/img and tokens. Pass 2's verdicts are the fitted threshold applied to pass 2's scores, so with the fallback rule above, pass 1's fitted metrics and pass 2's metrics agree whenever the scores agree. Scoring is deterministic, so they should agree; the evidence records both score lists and `max_score_mismatch`. A mismatch above 1e-3 does not raise mid-run: the entry is saved with `score_mismatch: true`, D1.4 prints a warning, and the lock cell refuses to lock a configuration built on a flagged entry (stop and report, never silently redo).

**Evidence.** `evidence/m1_dev_ladder.json` (v1, r1–r3) is untouched. r4 is saved write-once to `evidence/m1_dev_ladder_r4.json`, using the same entry schema plus `threshold`, `scores`, `selection_metrics`, `auroc` and `uncalibrated_metrics`. The D1.4 cell loads both, prints one combined table, and selects over the union.

**D1.7 (resolution).** If `CHOSEN_RUNG` is `r4_scored`, each size or processor setting is measured with the same two-pass flow, recalibrating the threshold for that setting (scores shift with the input). The table reports the LOO F1 next to the fitted F1. The size recommendation uses LOO F1 as its quality measure (same reasoning as `select_rung`) against s/img; for text rungs, LOO F1 equals F1. Otherwise D1.7 is unchanged.

**Lock.** `m1_final_config.json` gains `threshold`: `null` for text rungs, otherwise the threshold fitted for the chosen size and processor setting, read from the saved D1.7 entry. The lock refuses an entry flagged `score_mismatch`. `build_final_inspector` rebuilds the scored inspector from it. `inspect()` keeps its signature and return contract, plus `score` and `threshold` for r4.

**Cost.** Per inspection (what s/img and cost per 1,000 measure): two short forward passes plus one generation, roughly 1.5× r2's s/img. Per measurement (what the Colab session pays): pass 1 adds two more forward passes per image, so about 2× r2's time: roughly 3 minutes for D1.4's r4 on a T4, and, if r4 is chosen, about twice r2's time for each D1.7 setting (5 settings, roughly 15 minutes). The D1.4 and D1.7 columns will show the actual figures.

## Risks

- No separation (AUROC ≈ 0.5). Then r4's LOO F1 will not beat 0.667, `select_rung` keeps r2, and the write-up reports the measured lack of signal. Nothing is tuned against test.
- `continue_final_message` / prefill tokenization differs from expectations. Mitigation: a CPU test runs the real SmolVLM2 processor's chat template (no weights) and checks the prefill and candidate token spans.

## Left to the builder

Helper names, cell placement, and the exact table layout.

## Amendment 2026-12-07: r5_scored_fields

**What r4 showed** (`evidence/m1_dev_ladder_r4.json`): acc 0.929, P 1.000, R 0.857, F1 0.923, leave-one-out F1 0.923, dev AUROC 0.907, threshold +3.909, pass-1/pass-2 mismatch 0. All 24 GOOD verdicts used the text fallback, because every GOOD continuation was `"defect_type": null, "description": null`. The verdicts were right, but each GOOD note said "route to manual review", and C1.2 names "returning empty defect evidence" as a common mistake. The 3 errors are all missed contamination, scoring just under the threshold (3.35–3.77).

**Change.** `r5_scored_fields` is r4 with one difference: a GOOD verdict's continuation is prefilled through `{"verdict": "GOOD", "defect_type": null, "description": "`, so the model has to write the description as a string. The DEFECTIVE path is unchanged. Scores, threshold and verdicts are identical to r4 by construction; only the text fields, fallback count and s/img can differ. Under the existing `select_rung` rule (equal selection F1, then fewer fallbacks), r5 wins if it reduces fallbacks. It is saved write-once to `evidence/m1_dev_ladder_r5.json`. D1.7, the lock and `build_final_inspector` handle both scored rungs (`SCORED_RUNGS`).

## Amendment 2026-12-07 (2): r6_scored_type

**What r5 showed** (`evidence/m1_dev_ladder_r5.json`): fallbacks 0 (from 24), s/img 4.15, verdicts identical to r4. GOOD notes now carry real text ("No visible defects."). But all 18 DEFECTIVE notes are the same reply, `broken_large`, "A large crack on the rim; severe.", whatever the actual defect: the defect type is right for 7 of 18 (only the broken_large bottles), and every chip and contamination bottle is described as a large crack. That is r2's text collapse, still present after the verdict. Misleading evidence is the "empty defect evidence" mistake C1.2 warns about, in a worse form.

**Change.** `r6_scored_type` is r5 plus one more scored decision. After a DEFECTIVE verdict, the reply is prefilled with `{"verdict": "DEFECTIVE", "defect_type": "`, and each candidate `broken_large"`, `broken_small"`, `contamination"` is teacher-forced exactly like the verdict candidates (one forward pass each, log-probabilities summed over the candidate's tokens). The defect type is the candidate with the highest summed log-probability (ties: the order above). It is uncalibrated: 18 dev defects (7/7/4) are too few to fit per-type offsets honestly. The description is then generated after `{"verdict": "DEFECTIVE", "defect_type": "<type>", "description": "`. The GOOD path is r5's. A malformed continuation keeps the scored verdict and the scored type; only the description falls back. Each DEFECTIVE note also carries `type_logprobs`, so the evidence shows how close the choice was.

Scores, threshold and verdicts are identical to r4/r5 by construction (pass 1 is unchanged). Only the DEFECTIVE text, the fallback count and s/img (three extra forward passes per DEFECTIVE image) can change.

**Type accuracy and selection.** `type_accuracy(records)` is computed for every rung from its saved records: over images that are truly defective and predicted DEFECTIVE, the fraction whose note's `defect_type` equals the true type, with the confusion counts. Saved ladders give r1 0/21, r2 7/21, r3 8/21, r4 7/18, r5 7/18. `select_rung` gains it as the first tie-break: highest selection F1, then highest type accuracy, then fewest fallbacks, then fastest, then name. Type accuracy ranks before fallbacks because a wrong type is wrong evidence, while a fallback says "manual review". This changes no earlier choice: r1–r3 all lose to r4–r6 on selection F1. D1.4 and D1.7 show a type-accuracy column.

**Risks.** The model may not separate the types (small vs. large chips are subtle at this resolution). Then r6's type accuracy does not beat 7/18, `select_rung` keeps r5 (same F1, faster), and the write-up reports the measured limit. Nothing is tuned against test.

**Evidence.** r6 is saved write-once to `evidence/m1_dev_ladder_r6.json`. The rung behavior is one table, `SCORED_RUNG_OPTIONS` (`fields`, `types` per scored rung), used by D1.4, D1.7, the lock and `build_final_inspector`.

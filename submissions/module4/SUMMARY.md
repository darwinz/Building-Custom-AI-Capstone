# Module 4 · Optimized Analyst: completion summary

**Snapshot tag:** `m4-submission-1` (earlier tag: `m4-gate-frozen`, the frozen gate, pushed before any compressed arm generated a report). Notebook: `capstone_starter.ipynb`, Stage 4, saved with the outputs of the session's attempt v2 on one Colab T4.

**Served model:** the Module 3 Analyst, unchanged: Qwen2.5-1.5B-Instruct in 4-bit NF4 with run A from [`darwinz/risklens-analyst-qwen2.5-1.5b-lora`](https://huggingface.co/darwinz/risklens-analyst-qwen2.5-1.5b-lora), revision `1314c1000791fcd99f4237c019d18a335fe6d394`. The folded checkpoint is a private Drive cache and is not published.

## Summary

Before any compressed model generated a report, I froze a quality gate: at most 3.6 points of format drop (one row of 28) and 2.0 points of content drop. GitHub recorded its push at 2026-12-27T01:03:23Z; the tag `m4-gate-frozen` marks that commit.

I folded run A into its base, then measured four arms on the same 28 frozen rows: the reference, `folded_half` (the control), `folded_int8` and `folded_nf4`. Both candidates passed the numeric gate, `folded_nf4` at 0.00 / 0.44 points and `folded_int8` at 0.00 / -0.04. `folded_nf4` used 1070.2 MiB (ratio 2.75 against half precision). It ran at 2.1× the reference's throughput and cost 46% as much per 1,000 reports.

The paired-report review then found an unsupported change in each candidate's recommended action. `folded_nf4` names part SH-221, the dust screen, as a tip-over switch, and `folded_int8` has the user check whether someone stepped on the heater, which no document mentions. The cosine proxy missed both errors. By the gate's rule 3, the Module 3 reference is served: 28/28 format, 1140.6 MiB, $1.4720 per 1,000 reports. A reload in a fresh session matched.

## Where the evidence is

| Criterion | Evidence |
|---|---|
| C4.2 the gate precedes the comparison (must pass) | `evidence/gate_v1.json` (SHA-256 `d0fde335…`, created 2026-12-27T00:59:30Z), committed in `4aa6444`, which the tag `m4-gate-frozen` marks. GitHub's activity record shows the branch push that created `module4-optimized` at that commit at 2026-12-27T01:03:23Z, and Google Drive's creation times put the fold record at 2026-12-29T08:10:48Z and the first compressed arm file at 2026-12-29T08:13:30Z (see Order of events). The notebook's "✏️ D4.1" cell verifies the frozen file on every run and never rewrites it; `scripts/m4_gate.py` re-verifies it locally. The gate's `rationale` field justifies the tolerances for the use case. |
| C4.1 understanding of the optimization choice | Notebook "Technique note (C4.1)". The configurations: `ARM_SETTINGS` in `# M4-PURE: setup`, the gate's `candidate_settings` and `fold_recipe`, and `evidence/m4_build_v2.json` |
| C4.3 compression of the trained Analyst | `evidence/m4_build_v2.json` (the fold of run A, adapter SHA-256 `e8d5cda6…`, a hash for every folded file), `evidence/m4_arm_reference_v2.json`, `evidence/m4_arm_folded_half_v2.json`, `evidence/m4_arm_folded_int8_v2.json`, `evidence/m4_arm_folded_nf4_v2.json` (every generation, identity checks, footprints) and `evidence/m4_quality_v2.json` (scores, drops, verdicts, determinism); notebook D4.2 and "D4.3 · Same-row quality and gate verdicts" |
| C4.4 measured and qualified serving numbers | `evidence/m4_bench_v2.json`; notebook D4.4 cell and "D4.4 · How the serving numbers were measured" |
| C4.5 the decision respects the gate | `evidence/m4_review_v1.json` (the paired review, confirmed by me before freezing), `evidence/m4_decision_v1.json`, `evidence/m4_reload_v2.json`, `evidence/m4_checkpoint_v1.json`, `capstone_metrics.json` (`stage4_compression`); notebook "D4.3 · Decision note", the D4.3 contract cell (`analyst_report_compressed`) and the Module 4 checkpoint table |

## Results

| | reference | folded_half (control) | folded_int8 | folded_nf4 |
|---|---|---|---|---|
| Memory in use (ratio against folded_half) | 1140.6 MiB (2.58) | 2944.4 MiB (1.00) | 1694.9 MiB (1.74) | 1070.2 MiB (2.75) |
| format_ok | 28/28 | 27/28 | 28/28 | 28/28 |
| Format / content drop, points | | 3.57 / 0.02 | 0.00 / -0.04 | 0.00 / 0.44 |
| Gate | reference | control, no verdict | PASS | PASS |
| Paired review (6 rows) | | | unsupported change | unsupported change |
| Mean latency | 15.14 s | 4.45 s | 19.36 s | 6.98 s |
| Throughput | 8.9 tok/s | 26.8 tok/s | 6.1 tok/s | 18.7 tok/s |
| Cost per 1,000 reports | $1.4720 | $0.4322 | $1.8819 | $0.6785 |
| Outcome | **served** | | rejected | rejected |

The reference's 28 reports in this session are identical to Module 3's saved run A reports. `folded_int8` saves memory but is the slowest arm, likely because bitsandbytes dequantizes its 8-bit weights during every matrix multiply.

## Known issues

- **The GIVEN Module 5 cell records the gate's intended arm.** The combined Stage 4 / Module 5 check calls `record_metrics("stage4_ship", selected_arm=GATE["arm_to_ship"], …)`. It will record `folded_nf4`, although the decision serves the reference. GIVEN cells are not edited. In Module 5, the pipeline must call `analyst_report_compressed`, which follows `evidence/m4_decision_v1.json` and not the GATE, and a note beside the `stage4_ship` record must say which arm actually served.
- **The cosine proxy missed the decisive errors.** `folded_nf4`'s wrong part number left its content drop at 0.44 points. The review read only 6 of 28 rows per arm, so the unread rows may hold more such changes, in any arm.
- **The reference has its own errors.** On `space_heater-04` it recommends replacing a tip-over switch that is working as designed, and 2 of its 28 reports cite misspelled source ids (`m3_space_heeler_…`). The review judged changes relative to the reference, on 6 of 28 rows, not absolute correctness. The decision note lists these limits too.
- **The control's one format failure.** `folded_half` got 27/28 format: on `electric_shaver-05` it wrote severity `SEVERE`. The int8 and NF4 arms built from the same weights got 28/28. One row can't be separated from noise.
- **Attempt v1 and the run tag.** The first session lost its Colab VM overnight after the reference arm. Per the runbook, the whole run was repeated as attempt v2 on one VM. The reference file from attempt v1, `evidence/m4_arm_reference_v1.json`, is kept and matches v2 on 28 of 28 reports. The decision, review and checkpoint keep `v1` names because each is written once per module, and the frozen gate names `m4_decision_v1.json`. Commit `e600335`, pushed before attempt v2, added the run tag, a torchao check and a fold memory guard. The gate is unchanged.
- **Environment workarounds.** Colab ships torchao 0.10.0, which peft 0.21.2 refuses while folding, so it was uninstalled; no arm uses it, and the six recorded library versions are identical for every arm and the fold. The fold needs about 6.5 GiB of CPU RAM, so Colab's code-completion helper was stopped to make room.
- **The reload record's note is wrong for the reference.** `evidence/m4_reload_v2.json` says the 21.8 s includes loading the model "from the checked folder". In fact the time does not include loading: after the restart, the D3.4 load cell loaded the reference, and for the reference `_build_compressed` loads nothing. There is no folded folder either (`folder: null`). The 21.8 s is one generation, the first after the restart with no warm-up; the same row took 19.2 s in step 2a. The record is write-once, so the decision note corrects it.
- **Small sample, reused rows.** 28 rows, so one row is 3.57 format points. The rows were already used in Module 3, so here they are a regression check, not a fresh test.
- **Timing and price.** All timings come from one serial stream on one Colab T4, with 2 warm-ups and 28 timed runs per arm; the p95 is not a production SLA. The price is $0.35 per T4 GPU-hour, Google Cloud on-demand, GPU only, checked 2026-12-24. That is an assumption, not a bill.
- **Order of events.** File and commit timestamps are self-reported. The outside records are GitHub's and Google Drive's. GitHub's activity record shows the branch push that created `module4-optimized` at the gate commit `4aa6444` at 2026-12-27T01:03:23Z (the tag `m4-gate-frozen` points to that commit; the activity record lists no separate tag event), and the push of `e600335`, which added the `v2` run tag every compressed arm file carries, at 2026-12-29T07:24:26Z. Drive's creation times: attempt v1's reference arm 2026-12-28T08:26:05Z; in attempt v2, the reference arm 2026-12-29T08:08:27Z, the fold record 08:10:48Z, the first compressed arm file (`folded_half`) 08:13:30Z, `folded_int8` 08:23:23Z, `folded_nf4` 08:26:57Z, the quality record 08:37:53Z, the review 09:00:54Z and the decision 09:18:16Z.
- **Claude has several roles.** It drafted the gate, the code, the paired review and these notes. I approved the gate, ran Colab, made the two judgment calls in the review and confirmed it before it was frozen.
- **Saved outputs.** The Stage 4 outputs were spliced from the executed attempt-v2 notebook, matching cells by identical source; every other cell is unchanged. The step 2c cells ran after a restart, so their execution numbers are lower than step 2a's.
- **Not production-ready.** Serving the reference is the gate's fallback for this capstone, not a claim that any arm is production-ready.
